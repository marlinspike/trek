extends GdUnitTestSuite
## Changes must rebuild the picture exactly as src/begin/remote/changes.py does.


func test_the_game_s_own_example() -> void:
	var a := {"tick": 1, "own": {"1": {"x": 0.0, "y": 0.0}}, "gone": []}
	var changes := {"tick": 2, "own": {"1": {"x": 5.0}}, "gone": [3]}
	assert_dict(Changes.apply(a, changes)).is_equal({"tick": 2, "own": {"1": {"x": 5.0, "y": 0.0}}, "gone": [3]})


func test_removed_keys_go_and_a_dictionary_can_empty() -> void:
	var a := {"contacts": {"4": {"x": 1}, "5": {"x": 2}}, "proposal": {"text": "fire"}}
	var changes := {"contacts": {"$removed": ["4"]}, "proposal": {"$removed": ["text"]}}
	assert_dict(Changes.apply(a, changes)).is_equal({"contacts": {"5": {"x": 2}}, "proposal": {}})


func test_anything_not_a_dictionary_is_sent_whole() -> void:
	assert_that(Changes.apply({"a": 1}, [1, 2])).is_equal([1, 2])
	assert_dict(Changes.apply({"a": [1]}, {"a": [2, 3]})).is_equal({"a": [2, 3]})
	assert_dict(Changes.apply({"a": 5}, {"a": {"b": 1}})).is_equal({"a": {"b": 1}})
	assert_dict(Changes.apply({"a": {"b": 1}}, {"a": null})).is_equal({"a": null})
