import csv
import os
import tempfile
import threading
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from organizador.filesystem import FileService


class FileServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.data = self.root / "app-data"
        self.source = self.root / "source"
        self.source.mkdir()
        self.service = FileService(self.data)

    def tearDown(self):
        self.temp.cleanup()

    def test_scan_empty_directories_skips_hidden_contents(self):
        empty = self.source / "empty"
        empty.mkdir()
        hidden = self.source / "hidden"
        hidden.mkdir()
        (hidden / ".keep").write_text("hidden", encoding="utf-8")
        hidden_directory = self.source / "hidden-directory"
        hidden_directory.mkdir()
        (hidden_directory / ".hidden").mkdir()
        nonempty = self.source / "nonempty"
        nonempty.mkdir()
        (nonempty / "data.txt").write_text("data", encoding="utf-8")

        result = self.service.scan_empty_folders(self.source)

        self.assertEqual(result["paths"], [str(empty.resolve())])
        self.assertFalse(result["errors"])

    def test_preview_uses_year_category_and_avoids_existing_names(self):
        source_file = self.source / "report.txt"
        source_file.write_text("report", encoding="utf-8")
        timestamp = datetime(2024, 5, 1).timestamp()
        os.utime(source_file, (timestamp, timestamp))
        existing = self.source / "2024" / "05 - Mayo" / "Documentos"
        existing.mkdir(parents=True)
        (existing / "report.txt").write_text("existing", encoding="utf-8")

        result = self.service.preview_organization(self.source, "Modificación", True)

        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["year"], "2024")
        self.assertEqual(result["items"][0]["month"], "05 - Mayo")
        self.assertEqual(Path(result["items"][0]["destination"]), (existing / "report (2).txt").resolve())
        self.assertTrue(source_file.exists())

    def test_organize_with_backup_can_be_undone(self):
        source_file = self.source / "photo.jpg"
        source_file.write_bytes(b"image-data")
        timestamp = datetime(2025, 1, 2).timestamp()
        os.utime(source_file, (timestamp, timestamp))
        preview = self.service.preview_organization(self.source, by_type=False)
        backup = self.root / "backup"

        result = self.service.organize(preview["items"], backup)

        destination = Path(preview["items"][0]["destination"])
        self.assertEqual(len(result["moved"]), 1)
        self.assertFalse(source_file.exists())
        self.assertTrue((backup / "photo.jpg").exists())
        operation = self.service.history()[0]
        undo = self.service.undo_operation(operation["id"])
        self.assertEqual(len(undo["restored"]), 1)
        self.assertTrue(source_file.exists())
        self.assertFalse(destination.exists())
        self.assertEqual(source_file.read_bytes(), b"image-data")

    def test_latest_undoable_organization_skips_fully_undone_operations(self):
        first = self.source / "first.txt"
        first.write_text("first", encoding="utf-8")
        first_preview = self.service.preview_organization(self.source, by_type=False)
        self.service.organize(first_preview["items"])
        first_operation = self.service.history()[0]

        second = self.source / "second.txt"
        second.write_text("second", encoding="utf-8")
        second_preview = self.service.preview_organization(self.source, by_type=False)
        second_item = next(
            item for item in second_preview["items"] if Path(item["source"]).name == second.name
        )
        self.service.organize([second_item])
        second_operation = self.service.history()[0]

        self.assertEqual(
            self.service.latest_undoable_operation("files_organized")["id"],
            second_operation["id"],
        )
        self.service.undo_operation(second_operation["id"])
        self.assertEqual(
            self.service.latest_undoable_operation("files_organized")["id"],
            first_operation["id"],
        )

    def test_backup_cannot_be_created_inside_source(self):
        source_file = self.source / "file.txt"
        source_file.write_text("content", encoding="utf-8")
        preview = self.service.preview_organization(self.source)

        with self.assertRaises(ValueError):
            self.service.organize(preview["items"], self.source / "backup")
        self.assertTrue(source_file.exists())

    def test_cloud_sync_style_folder_with_spaces_and_unicode_is_supported(self):
        cloud_root = self.root / "Google Drive - Mi unidad"
        nested = cloud_root / "Fotos compartidas"
        nested.mkdir(parents=True)
        cloud_file = nested / "recuerdo.txt"
        cloud_file.write_text("archivo sincronizado", encoding="utf-8")

        result = self.service.search_files(cloud_root, name="recuerdo")

        self.assertEqual([item["path"] for item in result["items"]], [str(cloud_file.resolve())])
        self.assertFalse(result["errors"])

    def test_windows_shortcuts_and_cloud_internal_links_are_skipped(self):
        cloud_root = self.root / "Google Drive - Mi unidad"
        cloud_root.mkdir()
        shortcut = cloud_root / "Acceso directo.lnk"
        shortcut.write_bytes(b"shortcut")
        real_file = cloud_root / "archivo-real.txt"
        real_file.write_text("real", encoding="utf-8")
        internal = cloud_root / "shortcut-targets-by-id"
        internal.mkdir()
        (internal / "valor.lnk").write_bytes(b"shortcut")

        result = self.service.search_files(cloud_root)

        self.assertEqual([item["path"] for item in result["items"]], [str(real_file.resolve())])
        self.assertFalse(result["errors"])

    def test_protected_system_roots_remain_blocked(self):
        protected_root = FileService._resolved(self.source)
        with patch.object(FileService, "_system_roots", return_value=[protected_root]):
            with self.assertRaisesRegex(ValueError, "Windows o de programas instalados"):
                self.service.validate_root(protected_root)

    def test_delete_is_nonrecursive_and_undo_recreates_empty_folder(self):
        empty = self.source / "empty"
        empty.mkdir()
        occupied = self.source / "occupied"
        occupied.mkdir()
        (occupied / "file").write_text("x", encoding="utf-8")

        result = self.service.delete_empty_folders([empty, occupied])

        self.assertEqual(result["removed"], [str(empty.absolute())])
        self.assertTrue((occupied / "file").exists())
        operation = self.service.history()[0]
        undo = self.service.undo_operation(operation["id"])
        self.assertEqual(undo["restored"], [str(empty.absolute())])
        self.assertTrue(empty.is_dir())

    def test_delete_selected_or_all_history_only_removes_log_and_undo_data(self):
        first = self.source / "empty-one"
        second = self.source / "empty-two"
        first.mkdir()
        second.mkdir()
        self.service.delete_empty_folders([first])
        first_operation = self.service.history()[0]
        first_manifest = self.service.manifest_dir / f"{first_operation['id']}.json"
        self.service.delete_empty_folders([second])
        second_operation = self.service.history()[0]
        second_manifest = self.service.manifest_dir / f"{second_operation['id']}.json"

        deleted_one = self.service.delete_history(first_operation["id"])

        self.assertEqual(deleted_one["removed"], 1)
        self.assertEqual([item["id"] for item in self.service.history()], [second_operation["id"]])
        self.assertFalse(first_manifest.exists())
        self.assertTrue(second_manifest.exists())
        self.assertFalse(first.exists())
        self.assertFalse(second.exists())

        deleted_all = self.service.delete_history()

        self.assertEqual(deleted_all["removed"], 1)
        self.assertEqual(self.service.history(), [])
        self.assertFalse(second_manifest.exists())
        self.assertFalse(first.exists())
        self.assertFalse(second.exists())

    def test_duplicate_hashes_and_csv_export(self):
        one = self.source / "one.bin"
        two = self.source / "two.bin"
        one.write_bytes(b"same")
        two.write_bytes(b"same")

        result = self.service.find_duplicates(self.source)
        export = self.root / "results.csv"
        self.service.export_rows(str(export), [{"path": str(one), "size": 4}], ["path", "size"])

        self.assertEqual(result["duplicate_count"], 2)
        with export.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(rows[1], [str(one), "4"])

    def test_search_size_and_excel_export(self):
        pdf = self.source / "invoice.pdf"
        text = self.source / "notes.txt"
        pdf.write_bytes(b"12345")
        text.write_bytes(b"abc")
        timestamp = datetime(2023, 6, 15).timestamp()
        os.utime(pdf, (timestamp, timestamp))
        results = self.service.search_files(
            self.source, extension=".pdf", min_size=5, max_size=5,
            date_from=datetime(2023, 1, 1).date(), date_to=datetime(2023, 12, 31).date(),
        )
        size = self.service.folder_size(self.source)
        workbook = self.root / "results.xlsx"
        self.service.export_rows(str(workbook), [{"path": str(pdf), "size": 5}],
                                 ["path", "size"], excel=True)

        self.assertEqual([item["path"] for item in results["items"]], [str(pdf.resolve())])
        self.assertEqual(size["bytes"], 8)
        self.assertEqual(size["files"], 2)
        from openpyxl import load_workbook
        book = load_workbook(workbook, read_only=True)
        sheet = book.active
        self.assertEqual(list(sheet.values)[1], (str(pdf), 5))
        book.close()

    def test_scan_honors_cancel_request(self):
        cancel_event = threading.Event()
        cancel_event.set()

        with self.assertRaises(InterruptedError):
            self.service.scan_empty_folders(self.source, cancel_event)

    def test_date_scan_finds_matching_files_and_directories_inclusive(self):
        dated_folder = self.source / "old-folder"
        dated_folder.mkdir()
        nested_file = dated_folder / "outside-range.txt"
        nested_file.write_text("nested", encoding="utf-8")
        dated_file = self.source / "matching.txt"
        dated_file.write_text("file", encoding="utf-8")
        timestamp = datetime(2024, 5, 10, 12).timestamp()
        os.utime(dated_folder, (timestamp, timestamp))
        os.utime(dated_file, (timestamp, timestamp))

        result = self.service.scan_by_date(
            self.source, date(2024, 5, 10), date(2024, 5, 10), "Modificación"
        )

        self.assertEqual({Path(item["path"]).resolve() for item in result["items"]},
                         {dated_folder.resolve(), dated_file.resolve()})
        self.assertEqual({item["kind"] for item in result["items"]}, {"Carpeta", "Archivo"})

    def test_date_scan_can_filter_to_files_or_folders(self):
        folder = self.source / "matching-folder"
        folder.mkdir()
        file_path = self.source / "matching.txt"
        file_path.write_text("file", encoding="utf-8")
        timestamp = datetime(2024, 5, 10, 12).timestamp()
        os.utime(folder, (timestamp, timestamp))
        os.utime(file_path, (timestamp, timestamp))
        date_from = date(2024, 5, 10)

        files = self.service.scan_by_date(
            self.source, date_from, date_from, item_kind="Solo archivos"
        )
        folders = self.service.scan_by_date(
            self.source, date_from, date_from, item_kind="Solo carpetas"
        )

        self.assertEqual([item["kind"] for item in files["items"]], ["Archivo"])
        self.assertEqual([item["kind"] for item in folders["items"]], ["Carpeta"])

    def test_date_delete_sends_selected_folder_to_trash_and_skips_nested_duplicate(self):
        dated_folder = self.source / "dated-folder"
        dated_folder.mkdir()
        nested = dated_folder / "nested.txt"
        nested.write_text("nested", encoding="utf-8")
        timestamp = datetime(2024, 5, 10, 12).timestamp()
        os.utime(dated_folder, (timestamp, timestamp))
        os.utime(nested, (timestamp, timestamp))
        preview = self.service.scan_by_date(
            self.source, date(2024, 5, 10), date(2024, 5, 10), "Modificación"
        )
        selected_folder = next(item for item in preview["items"] if item["kind"] == "Carpeta")

        with patch("send2trash.send2trash") as trash:
            result = self.service.delete_by_date(
                [selected_folder], "Modificación", date(2024, 5, 10), date(2024, 5, 10)
            )

        self.assertEqual(
            [(item["path"], item["kind"]) for item in result["sent"]],
            [(str(dated_folder.resolve()), "Carpeta")],
        )
        trash.assert_called_once_with(str(dated_folder.resolve()))
        self.assertTrue(nested.exists())

    def test_date_delete_respects_selected_item_kind(self):
        dated_folder = self.source / "dated-folder"
        dated_folder.mkdir()
        timestamp = datetime(2024, 5, 10, 12).timestamp()
        os.utime(dated_folder, (timestamp, timestamp))
        item = {
            "path": str(dated_folder.resolve()),
            "root": str(self.source.resolve()),
        }

        with patch("send2trash.send2trash") as trash:
            result = self.service.delete_by_date(
                [item], "Modificación", date(2024, 5, 10), date(2024, 5, 10),
                item_kind="Solo archivos",
            )

        self.assertEqual(result["sent"], [])
        self.assertTrue(any("solo archivos" in error for error in result["errors"]))
        trash.assert_not_called()
        self.assertTrue(dated_folder.exists())

    def test_date_delete_blocks_recursive_folder_containing_hidden_data(self):
        dated_folder = self.source / "dated-folder"
        dated_folder.mkdir()
        (dated_folder / ".private").write_text("private", encoding="utf-8")
        timestamp = datetime(2024, 5, 10, 12).timestamp()
        os.utime(dated_folder, (timestamp, timestamp))
        preview = self.service.scan_by_date(
            self.source, date(2024, 5, 10), date(2024, 5, 10), "Modificación"
        )
        selected_folder = next(item for item in preview["items"] if item["kind"] == "Carpeta")

        with patch("send2trash.send2trash") as trash:
            result = self.service.delete_by_date(
                [selected_folder], "Modificación", date(2024, 5, 10), date(2024, 5, 10)
            )

        self.assertEqual(result["sent"], [])
        self.assertTrue(any("oculto o del sistema" in error for error in result["errors"]))
        trash.assert_not_called()
        self.assertTrue((dated_folder / ".private").exists())


if __name__ == "__main__":
    unittest.main()
