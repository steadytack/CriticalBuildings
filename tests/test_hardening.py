"""Guards on inputs that reach the file system or SQL: zip members that try to leave the restore folder, and table and
ORDER BY names that the store interpolates into SQL."""
import io
import zipfile

import pytest

from critical_buildings import retention
from critical_buildings.control.store import ControlError


def _zip(members):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members:
            z.writestr(name, data)
    buf.seek(0)
    return zipfile.ZipFile(buf)


@pytest.mark.parametrize("name", ["../escape.txt", "a/../../escape.txt", "/abs.txt", "C:/win.txt", "..\\escape.txt"])
def test_zip_members_outside_the_folder_are_refused(tmp_path, name):
    dest = tmp_path / "restore"
    with _zip([("ok.txt", "fine"), (name, "bad")]) as z, pytest.raises(ValueError, match="outside the restore folder"):
        retention._extract_inside(z, dest)
    assert not (tmp_path / "escape.txt").exists()
    assert not (dest / "ok.txt").exists()          # nothing is written when any member is refused


def test_normal_zip_members_are_extracted(tmp_path):
    dest = tmp_path / "restore"
    with _zip([("a.txt", "one"), ("sub/b.txt", "two")]) as z:
        retention._extract_inside(z, dest)
    assert (dest / "a.txt").read_text() == "one"
    assert (dest / "sub" / "b.txt").read_text() == "two"


def test_unknown_table_name_is_refused(store):
    with pytest.raises(ControlError, match="Unknown table"):
        store.table_df("rule; DROP TABLE rule")


def test_known_table_with_order_still_works(store):
    df = store.table_df("rule", "rule_ref DESC")
    assert list(df.columns)            # reads fine


@pytest.mark.parametrize("order", ["rule_ref; DROP TABLE rule", "rule_ref (SELECT 1)", "rule_ref--"])
def test_hostile_order_by_is_refused(store, order):
    with pytest.raises(ControlError, match="ORDER BY"):
        store.table_df("rule", order)
