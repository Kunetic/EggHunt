"""Tests for adding, moving, deleting, splitting and merging walls."""

from pathlib import Path

import pytest

from scene_toolkit.layout.item_edits import delete_item
from scene_toolkit.layout.layout_file import check_layout, load_layout
from scene_toolkit.layout.wall_edits import (
    add_wall,
    delete_wall,
    move_node,
    move_wall,
    split_wall,
)

TEST_ROOM = Path(__file__).parent / "data" / "test_room.json"
RADIUS = 0.15


@pytest.fixture
def layout():
    return load_layout(TEST_ROOM)


def test_wall_in_open_space_gets_two_new_nodes(layout) -> None:
    new, end_node = add_wall(layout, (1.0, 1.0), (2.0, 1.0), RADIUS)

    assert len(new.walls) == 5
    assert len(new.nodes) == 6
    assert (new.nodes[end_node].x, new.nodes[end_node].y) == (2.0, 1.0)
    check_layout(new)


def test_wall_starting_on_a_wall_splits_it_into_a_t_junction(layout) -> None:
    # Start on the west wall (w4, running from n4 at y=5 down to n1 at y=0).
    new, _ = add_wall(layout, (0.02, 2.0), (2.0, 2.0), RADIUS)

    assert len(new.walls) == 6
    t_node = [node for node in new.nodes.values() if (node.x, node.y) == pytest.approx((0.0, 2.0))]
    assert len(t_node) == 1
    assert len(new.walls_at(t_node[0].id)) == 3
    check_layout(new)


def test_wall_between_two_existing_nodes_reuses_them(layout) -> None:
    new, end_node = add_wall(layout, (0.0, 0.0), (4.0, 5.0), RADIUS)

    assert end_node == "n3"
    assert len(new.nodes) == 4


def test_duplicate_wall_is_refused(layout) -> None:
    with pytest.raises(ValueError, match="already a wall"):
        add_wall(layout, (0.0, 0.0), (4.0, 0.0), RADIUS)


def test_splitting_moves_openings_to_their_half(layout) -> None:
    # The window on w2 runs from 1.5 to 2.7 meters along the wall; split at 4 meters.
    new, node_id = split_wall(layout, "w2", 4.0, 4.0)

    window = next(opening for opening in new.openings if opening.id == "window1")
    assert window.wall == "w2"
    assert window.offset == pytest.approx(1.5)

    # Split at 1 meter instead: the window moves to the second half.
    new, node_id = split_wall(layout, "w2", 4.0, 1.0)
    window = next(opening for opening in new.openings if opening.id == "window1")
    assert window.wall != "w2"
    assert window.offset == pytest.approx(0.5)
    check_layout(new)


def test_splitting_through_a_door_is_refused(layout) -> None:
    with pytest.raises(ValueError, match="can't connect through a door"):
        split_wall(layout, "w1", 0.9, 0.0)


def test_deleting_the_inner_wall_of_a_t_junction_merges_the_outer_wall_back(layout) -> None:
    with_t, _ = add_wall(layout, (0.0, 2.0), (2.0, 2.0), RADIUS)
    inner = with_t.walls[-1]

    new = delete_wall(with_t, inner.id)

    assert len(new.walls) == 4
    assert len(new.nodes) == 4
    check_layout(new)


def test_merging_keeps_openings_in_place(layout) -> None:
    # Split the window wall, then delete a wall at the split node's neighbor to trigger a merge.
    split, node_id = split_wall(layout, "w2", 4.0, 1.0)
    merged = delete_item(*add_and_return_new_wall(split, node_id))

    window = next(opening for opening in merged.openings if opening.id == "window1")
    assert window.wall == "w2"
    assert window.offset == pytest.approx(1.5)
    check_layout(merged)


def add_and_return_new_wall(layout, node_id):
    """Add a wall from a node into the room and return the layout and that wall's id."""

    node = layout.nodes[node_id]
    new, _ = add_wall(layout, (node.x, node.y), (node.x - 1.0, node.y), RADIUS)

    return new, new.walls[-1].id


def test_moving_a_node_onto_another_node_joins_them(layout) -> None:
    new, end_node = add_wall(layout, (1.0, 1.0), (2.0, 1.0), RADIUS)
    start_node = new.walls[-1].start

    joined = move_node(new, end_node, 3.98, 0.03, RADIUS)

    assert end_node not in joined.nodes
    assert any({wall.start, wall.end} == {start_node, "n2"} for wall in joined.walls)
    check_layout(joined)


def test_moving_a_node_to_open_space_snaps_to_the_grid(layout) -> None:
    new = move_node(layout, "n3", 4.52, 5.07, RADIUS)

    assert (new.nodes["n3"].x, new.nodes["n3"].y) == (4.5, 5.1)


def test_moving_a_wall_moves_both_nodes_by_whole_grid_steps(layout) -> None:
    new = move_wall(layout, "w3", 0.0, 0.47)

    assert new.nodes["n3"].y == pytest.approx(5.5)
    assert new.nodes["n4"].y == pytest.approx(5.5)
    assert new.nodes["n1"].y == 0.0


def test_deleting_a_node_removes_its_walls_and_their_openings(layout) -> None:
    new = delete_item(layout, "n2")

    assert {wall.id for wall in new.walls} == {"w3", "w4"}
    assert new.openings == []
    check_layout(new)
