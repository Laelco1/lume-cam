"""Check the comparison without talking to hardware or the PC receiver."""

from unittest.mock import patch
import diagnostico as diag

original = dict(action="apply", lens="front", format="1080p30", portrait=False)
state = dict(
    mode="USB",
    live=True,
    preview_clients=1,
    sessions=1,
    recording=False,
    settings=original,
    capture=[1920, 1080],
)
changes = []


def fake(settings=None):
    if settings:
        changes.append(settings)
        state["capture"] = (
            [2160, 3840] if settings["format"] == "2160p30" else [1080, 1920]
        )
    return state.copy()


with (
    patch.object(diag, "status", fake),
    patch.object(diag.time, "sleep"),
    patch.object(diag, "measure") as measure,
):
    diag.compare(state.copy(), 1)
    assert measure.call_count == 2 and changes[-1] == original
    assert [item["format"] for item in changes[:2]] == ["1080p30", "2160p30"]
    state["recording"] = True
    try:
        diag.compare(state.copy(), 1)
    except RuntimeError:
        assert len(changes) == 3
    else:
        raise AssertionError("Changed the camera while recording")
print("Comparison and settings restoration OK")
