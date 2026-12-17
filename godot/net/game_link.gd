class_name GameLink
extends Node
## The screen's end of the conversation with the game (docs/protocol/README.md).
##
## The screen starts the game, not the other way round: it listens on a local port, starts
## `python -m begin --serve` with that address and a one-time password in its environment, takes the game's
## call, and checks the password in its first message. From then on the game sends the battle's picture, its
## changes and its news, and the screen sends requests and notices. When this node leaves the tree the connection
## closes, and the game, which watches its socket and its parent process, ends within a few seconds.

signal hello(params: Dictionary)
signal battle_started(params: Dictionary)
signal picture_changed(picture: Dictionary)
signal news(items: Array)
signal battle_ended(why: String)
## Any other notice (the voice's: `voice.heard`, `voice.say` and the rest), for whoever wants it.
signal notice(method: String, params: Dictionary)
## The connection is gone: the game ended, refused us, or broke the protocol.
signal closed(why: String)

const ALIVE_EVERY := 1.0        # seconds between `screen.alive` in real time; the game waits 3 before giving up
const CONNECT_WAIT := 60.0      # seconds the game may take to start and call back
const PROTOCOL := 10             # the protocol this screen speaks (remote/schema.py PROTOCOL_VERSION)
const ENDED := "the game ended"
const NO_CALL := "the game didn't call back"
const QUIT_WAIT := 3.0          # seconds the game may take to end after we close, before it is stopped

## Set by `start`, read by anyone.
var lockstep := false
var battle: Dictionary = {}           # the `battle.started` params of the battle under way; empty between battles
var picture: Dictionary = {}          # the picture as the game last described it
var hello_params: Dictionary = {}
var pid := -1
var decode_usec := 0                  # how long rebuilding the last picture took
var state := "idle"                   # idle | waiting | connected | closed

var _server := TCPServer.new()
var _peer: StreamPeerTCP
var _reader := Framing.Reader.new()
var _token := ""
var _next_id := 1
var _pending: Dictionary = {}         # request id -> Callable(result, error)
var _since_sent := 0.0
var _waited := 0.0


## Start the game and wait for its call. `args` follow `--serve` (for example ["--preset", "fleet-action"]).
## `python` names the Python to run it with; empty, the launcher chooses (the downloadable game's own program,
## or the checkout's Python). Returns false if the screen can't listen or the game can't be started.
func start(python: String, args: PackedStringArray, use_lockstep := false, env: Dictionary = {}) -> bool:
	lockstep = use_lockstep
	if not listen():
		return false
	var program := Launcher.game_command(python)
	var cmd := program.slice(1)
	cmd.append("--serve")
	cmd.append_array(args)
	if lockstep:
		cmd.append("--lockstep")
	var all_env := env.duplicate()
	all_env.merge(game_env())
	pid = Launcher.spawn(program[0], cmd, all_env)
	if pid < 0:
		_close("couldn't start the game with %s" % program[0])
		return false
	return true


## Listen for the game's call, with a fresh one-time password. `start` does this before starting the game; a test
## can do it alone and play the game's part itself.
func listen() -> bool:
	if _server.listen(0, "127.0.0.1") != OK:
		_close("couldn't listen for the game on this computer")
		return false
	_token = Crypto.new().generate_random_bytes(16).hex_encode()
	state = "waiting"
	return true


## What the game needs in its environment to call back: where we listen, and the password.
func game_env() -> Dictionary:
	return {"BEGIN_SCREEN": "127.0.0.1:%d" % _server.get_local_port(), "BEGIN_TOKEN": _token}


## Ask the game something. `answer`, if given, is called with (result, error); error is an empty dictionary when
## the request succeeded, else the game's JSON-RPC error {code, message}.
func request(method: String, params: Dictionary = {}, answer: Callable = Callable()) -> int:
	var id := _next_id
	_next_id += 1
	if answer.is_valid():
		_pending[id] = answer
	_send({"jsonrpc": "2.0", "id": id, "method": method, "params": params})
	return id


## Tell the game something, wanting no answer.
func notify(method: String, params: Dictionary = {}) -> void:
	_send({"jsonrpc": "2.0", "method": method, "params": params})


## Lockstep only: run the battle `seconds` further. `done` is called once the game has played and sent it.
func step(seconds: float, done: Callable = Callable()) -> void:
	request("clock.step", {"seconds": seconds}, done)


## Lockstep only: run the battle `seconds` further and wait here until it has been played and sent (up to
## `timeout` seconds). For filming, where every frame must show exactly its own moment of the battle.
func step_now(seconds: float, timeout := 10.0) -> bool:
	var done := [false]
	step(seconds, func(_r: Variant, _e: Variant) -> void: done[0] = true)
	var until := Time.get_ticks_msec() + int(timeout * 1000.0)
	while not done[0] and state == "connected" and Time.get_ticks_msec() < until:
		_process(0.0)
		if not done[0]:
			OS.delay_usec(200)
	return done[0]


## Wait here until the game has called back and sent its first picture (up to `timeout` seconds). For filming,
## so the first frame already shows the battle.
func wait_for_picture(timeout := 60.0) -> bool:
	var until := Time.get_ticks_msec() + int(timeout * 1000.0)
	while picture.is_empty() and state != "closed" and Time.get_ticks_msec() < until:
		_process(0.01)
		OS.delay_msec(10)
	return not picture.is_empty()


func stop() -> void:
	_close("the screen closed")


## Whether the connection ended because the game stopped without saying goodbye (a crash, or it was killed).
func crashed(why: String) -> bool:
	return why == ENDED or why == NO_CALL


## Start the game again after it stopped: a fresh connection and password, the same as `start`.
func restart(python: String, args: PackedStringArray, use_lockstep := false) -> bool:
	if state != "closed":
		return false
	_server = TCPServer.new()
	_peer = null
	_reader = Framing.Reader.new()
	battle = {}
	picture = {}
	hello_params = {}
	pid = -1
	_waited = 0.0
	_since_sent = 0.0
	return start(python, args, use_lockstep)


func _process(delta: float) -> void:
	match state:
		"waiting":
			_waited += delta
			if _server.is_connection_available():
				_peer = _server.take_connection()
				_peer.set_no_delay(true)
				_server.stop()               # one game, one call: nobody else may connect
				state = "connected"
			elif _waited > CONNECT_WAIT or (pid > 0 and not OS.is_process_running(pid)):
				_close(NO_CALL)
		"connected":
			_peer.poll()
			if _peer.get_status() != StreamPeerTCP.STATUS_CONNECTED:
				_close(ENDED)
				return
			var available := _peer.get_available_bytes()
			if available > 0:
				var got: Array = _peer.get_partial_data(available)
				if got[0] == OK:
					for message: Variant in _reader.feed(got[1]):
						_hear(message)
						if state != "connected":
							return
				if _reader.broken != "":
					_close("the game's messages stopped making sense: " + _reader.broken)
					return
			_since_sent += delta
			if not lockstep and _since_sent >= ALIVE_EVERY and not hello_params.is_empty():
				notify("screen.alive")


func _exit_tree() -> void:
	_close("the screen closed")


func _hear(message: Variant) -> void:
	if not message is Dictionary:
		_close("the game sent something that isn't a message")
		return
	var m: Dictionary = message
	if hello_params.is_empty():
		# The first word must be the game's hello, with our password: anything else is not our game.
		var params: Dictionary = m.get("params", {})
		if m.get("method") == "server.bye":     # the game couldn't start (no battle to pick up...): say why
			_close(str(params.get("why", "the game said goodbye")))
			return
		if m.get("method") != "server.hello" or params.get("token") != _token:
			_close("whatever called back didn't know the password")
			return
		if int(params.get("protocol", 0)) != PROTOCOL:
			_close("the game speaks protocol %s and this screen %d: update one of them" % [params.get("protocol"), PROTOCOL])
			return
		hello_params = params
		hello.emit(params)
		return
	if m.has("id") and not m.has("method"):
		var answer: Variant = _pending.get(int(m["id"]))
		_pending.erase(int(m["id"]))
		if answer is Callable and (answer as Callable).is_valid():
			(answer as Callable).call(m.get("result"), m.get("error", {}))
		return
	var params: Dictionary = m.get("params", {})
	match m.get("method"):
		"battle.started":
			battle = params
			picture = {}
			battle_started.emit(params)
		"battle.picture":
			var began := Time.get_ticks_usec()
			if params.has("full"):
				picture = params["full"]
			else:
				picture = Changes.apply(picture, params.get("changes", {}))
			decode_usec = Time.get_ticks_usec() - began
			picture_changed.emit(picture)
		"battle.news":
			news.emit(params.get("items", []))
		"battle.ended":
			battle = {}
			battle_ended.emit(str(params.get("why", "")))
		"server.bye":
			_close(str(params.get("why", "the game stopped")))
		_:
			notice.emit(str(m.get("method", "")), params)


func _send(message: Dictionary) -> void:
	if state != "connected":
		return
	_peer.put_data(Framing.encode(message))
	_since_sent = 0.0


func _close(why: String) -> void:
	if state == "closed":
		return
	var was := state
	state = "closed"
	_server.stop()
	if _peer != null:
		_peer.disconnect_from_host()
	if pid > 0:
		Launcher.reap(pid, QUIT_WAIT)
	for answer: Callable in _pending.values():
		if answer.is_valid():
			answer.call(null, {"code": -1, "message": why})
	_pending.clear()
	if was != "idle":
		closed.emit(why)
