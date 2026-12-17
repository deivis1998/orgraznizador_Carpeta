import csv
import hashlib
import json
import os
import shutil
import stat
import uuid
from datetime import datetime
from pathlib import Path


YEAR_FOLDER_NAMES = {"Sin fecha identificada"}
MONTH_FOLDER_NAMES = {
    1: "01 - Enero",
    2: "02 - Febrero",
    3: "03 - Marzo",
    4: "04 - Abril",
    5: "05 - Mayo",
    6: "06 - Junio",
    7: "07 - Julio",
    8: "08 - Agosto",
    9: "09 - Septiembre",
    10: "10 - Octubre",
    11: "11 - Noviembre",
    12: "12 - Diciembre",
}
HIDDEN_ATTRIBUTE = getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 0x2)
SYSTEM_ATTRIBUTE = getattr(stat, "FILE_ATTRIBUTE_SYSTEM", 0x4)
REPARSE_POINT_ATTRIBUTE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
WINDOWS_LINK_FOLDER_NAMES = {
    "shortcut-targets-by-id",
    "shortcut-targets",
}


def app_data_dir():
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        base = str(Path.home() / "AppData" / "Local")
    path = Path(base) / "OrganizadorWindows"
    path.mkdir(parents=True, exist_ok=True)
    return path


class FileService:
    def __init__(self, data_dir=None):
        self.data_dir = Path(data_dir) if data_dir else app_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.data_dir / "operations.jsonl"
        self.manifest_dir = self.data_dir / "manifests"
        self.manifest_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _resolved(path):
        return Path(path).expanduser().resolve(strict=False)

    @staticmethod
    def _system_roots():
        roots = []
        for key in ("SystemRoot", "WINDIR", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
            value = os.environ.get(key)
            if value:
                roots.append(Path(value).resolve(strict=False))
        return roots

    @classmethod
    def is_protected_path(cls, path):
        candidate = cls._resolved(path)
        for root in cls._system_roots():
            try:
                candidate.relative_to(root)
                return True
            except ValueError:
                continue
        return False

    @staticmethod
    def is_hidden_or_system(path):
        candidate = Path(path)
        if candidate.name.startswith("."):
            return True
        try:
            attributes = candidate.stat(follow_symlinks=False).st_file_attributes
        except (AttributeError, OSError):
            return False
        return bool(attributes & (HIDDEN_ATTRIBUTE | SYSTEM_ATTRIBUTE))

    @staticmethod
    def is_windows_link(path):
        candidate = Path(path)
        if candidate.suffix.casefold() in {".lnk", ".url"}:
            return True
        if candidate.name.casefold() in WINDOWS_LINK_FOLDER_NAMES:
            return True
        if candidate.is_symlink():
            return True
        isjunction = getattr(os.path, "isjunction", None)
        if isjunction and isjunction(str(candidate)):
            return True
        try:
            attributes = candidate.stat(follow_symlinks=False).st_file_attributes
            if candidate.is_dir() and attributes & REPARSE_POINT_ATTRIBUTE:
                return True
        except (AttributeError, OSError):
            pass
        return False

    @classmethod
    def validate_root(cls, root):
        path = cls._resolved(root)
        try:
            details = path.stat()
        except OSError as error:
            raise ValueError(
                f"No se puede acceder a «{path}»: {error.strerror or error}. "
                "Compruebe los permisos y que la unidad o carpeta sincronizada esté disponible."
            ) from error
        if not stat.S_ISDIR(details.st_mode):
            raise ValueError("Seleccione una carpeta existente y accesible.")
        if cls.is_protected_path(path):
            raise ValueError("No se permite trabajar dentro de carpetas de Windows o de programas instalados.")
        if cls.is_hidden_or_system(path):
            raise ValueError("No se permite trabajar dentro de una carpeta oculta o del sistema.")
        return path

    @staticmethod
    def _check_cancel(cancel_event):
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("La operación fue cancelada.")

    @classmethod
    def _walk(cls, root, cancel_event=None, progress=None, skip_year_folders=False, errors=None):
        root = cls.validate_root(root)
        count = 0

        def on_error(error):
            if errors is not None:
                errors.append(f"{error.filename}: {error.strerror or error}")

        for current, dirs, files in os.walk(root, topdown=True, onerror=on_error, followlinks=False):
            cls._check_cancel(cancel_event)
            current_path = Path(current)
            filtered = []
            for name in dirs:
                child = current_path / name
                if cls.is_hidden_or_system(child) or cls.is_protected_path(child) or cls.is_windows_link(child):
                    continue
                if skip_year_folders and current_path == root and (
                    (len(name) == 4 and name.isdigit()) or name in YEAR_FOLDER_NAMES
                ):
                    continue
                filtered.append(name)
            dirs[:] = filtered
            for name in files:
                candidate = current_path / name
                if cls.is_windows_link(candidate):
                    continue
                if cls.is_hidden_or_system(candidate) or cls.is_protected_path(candidate):
                    continue
                count += 1
                if progress and count % 100 == 0:
                    progress(count, str(candidate))
                yield candidate

    def scan_empty_folders(self, root, cancel_event=None, progress=None):
        root = self.validate_root(root)
        errors = []
        found = []

        def on_error(error):
            errors.append(f"{error.filename}: {error.strerror or error}")

        visited = 0
        for current, dirs, files in os.walk(root, topdown=True, onerror=on_error, followlinks=False):
            self._check_cancel(cancel_event)
            current_path = Path(current)
            original_dirs = list(dirs)
            dirs[:] = [
                name for name in dirs
                if not self.is_hidden_or_system(current_path / name)
                and not self.is_protected_path(current_path / name)
                and not self.is_windows_link(current_path / name)
            ]
            has_excluded_directory = len(original_dirs) != len(dirs)
            visited += 1
            if not dirs and not files and not has_excluded_directory and current_path != root:
                found.append(str(current_path))
            if progress and visited % 100 == 0:
                progress(visited, str(current_path))
        return {"paths": found, "visited": visited, "errors": errors}

    def scan_by_date(self, root, start_date, end_date, date_kind="Modificación",
                     cancel_event=None, progress=None, item_kind="Archivos y carpetas"):
        root = self.validate_root(root)
        if date_kind not in {"Creación", "Modificación"}:
            raise ValueError("Seleccione creación o modificación como fecha de referencia.")
        if item_kind not in {"Archivos y carpetas", "Solo archivos", "Solo carpetas"}:
            raise ValueError("Seleccione archivos, carpetas o ambos como tipo de elemento.")
        if start_date > end_date:
            raise ValueError("La fecha inicial no puede ser posterior a la fecha final.")

        errors = []
        items = []
        visited = 0

        def on_error(error):
            errors.append(f"{error.filename}: {error.strerror or error}")

        for current, dirs, files in os.walk(root, topdown=True, onerror=on_error, followlinks=False):
            self._check_cancel(cancel_event)
            current_path = Path(current)
            visible_dirs = []
            for name in dirs:
                candidate = current_path / name
                if self.is_windows_link(candidate) or self.is_hidden_or_system(candidate) or self.is_protected_path(candidate):
                    continue
                visible_dirs.append(name)
                if item_kind == "Solo archivos":
                    continue
                try:
                    dated = self._file_date(candidate, date_kind)
                    if dated and start_date <= dated.date() <= end_date:
                        items.append({
                            "path": str(candidate),
                            "root": str(root),
                            "kind": "Carpeta",
                            "date": dated.strftime("%Y-%m-%d %H:%M:%S"),
                            "size": None,
                            "details": "Se enviará la carpeta completa con todo su contenido a la Papelera.",
                        })
                except OSError as error:
                    errors.append(f"No se pudo consultar {candidate}: {error}")
            dirs[:] = visible_dirs

            for name in files:
                candidate = current_path / name
                if self.is_windows_link(candidate) or self.is_hidden_or_system(candidate) or self.is_protected_path(candidate):
                    continue
                if item_kind == "Solo carpetas":
                    continue
                try:
                    dated = self._file_date(candidate, date_kind)
                    if dated and start_date <= dated.date() <= end_date:
                        items.append({
                            "path": str(candidate),
                            "root": str(root),
                            "kind": "Archivo",
                            "date": dated.strftime("%Y-%m-%d %H:%M:%S"),
                            "size": candidate.stat().st_size,
                            "details": "El archivo se enviará a la Papelera.",
                        })
                except OSError as error:
                    errors.append(f"No se pudo consultar {candidate}: {error}")
            visited += 1
            if progress and visited % 100 == 0:
                progress(visited, str(current_path))

        items.sort(key=lambda item: (item["date"], item["path"].casefold()))
        return {"items": items, "visited": visited, "errors": errors}

    @classmethod
    def _recursive_delete_error(cls, root):
        problem = []

        def on_error(error):
            problem.append(f"No se pudo revisar {error.filename}: {error.strerror or error}")

        for current, dirs, files in os.walk(root, topdown=True, onerror=on_error, followlinks=False):
            current_path = Path(current)
            for name in dirs + files:
                child = current_path / name
                if cls.is_windows_link(child):
                    problem.append(f"Contiene un enlace simbólico: {child}")
                elif cls.is_hidden_or_system(child):
                    problem.append(f"Contiene un elemento oculto o del sistema: {child}")
                elif cls.is_protected_path(child):
                    problem.append(f"Contiene una ruta protegida: {child}")
            dirs[:] = [
                name for name in dirs
                if not cls.is_windows_link(current_path / name)
                and not cls.is_hidden_or_system(current_path / name)
                and not cls.is_protected_path(current_path / name)
            ]
        return problem[0] if problem else None

    def delete_by_date(self, items, date_kind, start_date, end_date, cancel_event=None, progress=None,
                       item_kind="Archivos y carpetas"):
        if date_kind not in {"Creación", "Modificación"}:
            raise ValueError("Seleccione creación o modificación como fecha de referencia.")
        if item_kind not in {"Archivos y carpetas", "Solo archivos", "Solo carpetas"}:
            raise ValueError("Seleccione archivos, carpetas o ambos como tipo de elemento.")
        if start_date > end_date:
            raise ValueError("La fecha inicial no puede ser posterior a la fecha final.")

        try:
            from send2trash import send2trash
        except ImportError as error:
            raise RuntimeError("Falta Send2Trash. Instale las dependencias del proyecto para usar la Papelera.") from error

        sent = []
        errors = []
        removed_folders = []
        ordered_items = sorted(items, key=lambda item: len(Path(item["path"]).parts))
        try:
            for index, item in enumerate(ordered_items, 1):
                self._check_cancel(cancel_event)
                path = Path(item["path"]).absolute()
                try:
                    root = self.validate_root(item["root"])
                except (OSError, ValueError) as error:
                    errors.append(f"No se pudo validar la carpeta analizada para {path}: {error}")
                    continue
                if any(path == folder or folder in path.parents for folder in removed_folders):
                    continue
                try:
                    path.relative_to(root)
                except ValueError:
                    errors.append(f"Se omitió una ruta fuera de la carpeta analizada: {path}")
                    continue
                if path == root:
                    errors.append(f"No se permite enviar la carpeta raíz seleccionada a la Papelera: {path}")
                    continue
                if self.is_windows_link(path) or any(self.is_windows_link(parent) for parent in path.parents):
                    errors.append(f"Se omitió un enlace simbólico o una ruta redirigida: {path}")
                    continue
                if self.is_protected_path(path) or self.is_hidden_or_system(path):
                    errors.append(f"Se omitió una ruta protegida, oculta o del sistema: {path}")
                    continue
                try:
                    is_folder = path.is_dir()
                    if item_kind == "Solo archivos" and is_folder:
                        errors.append(f"Se omitió una carpeta; el filtro actual permite solo archivos: {path}")
                        continue
                    if item_kind == "Solo carpetas" and not is_folder:
                        errors.append(f"Se omitió un archivo; el filtro actual permite solo carpetas: {path}")
                        continue
                    dated = self._file_date(path, date_kind)
                    if dated is None or not start_date <= dated.date() <= end_date:
                        errors.append(f"La fecha cambió o está fuera del rango; no se eliminó: {path}")
                        continue
                    if not is_folder and not path.is_file():
                        errors.append(f"El elemento ya no existe o no es accesible: {path}")
                        continue
                    if is_folder:
                        unsafe_reason = self._recursive_delete_error(path)
                        if unsafe_reason:
                            errors.append(f"No se envió la carpeta por seguridad ({unsafe_reason}): {path}")
                            continue
                    send2trash(str(path))
                    sent.append({"path": str(path), "kind": "Carpeta" if is_folder else "Archivo"})
                    if is_folder:
                        removed_folders.append(path)
                except OSError as error:
                    errors.append(f"No se pudo enviar a la Papelera {path}: {error}")
                if progress:
                    progress(index, str(path))
        except InterruptedError:
            if sent:
                self._record("date_delete_to_recycle_bin", "Eliminación por fecha (Papelera)", sent, [])
            raise

        if sent:
            self._record("date_delete_to_recycle_bin", "Eliminación por fecha (Papelera)", sent, [])
        return {"sent": sent, "errors": errors}

    def delete_empty_folders(self, paths):
        removed = []
        errors = []
        for value in paths:
            path = Path(value).absolute()
            if self.is_windows_link(path):
                errors.append(f"No se eliminó un enlace simbólico: {path}")
                continue
            if any(self.is_windows_link(parent) for parent in path.parents):
                errors.append(f"No se eliminó una ruta bajo un enlace simbólico: {path}")
                continue
            if self.is_protected_path(path):
                errors.append(f"No se eliminó una carpeta protegida: {path}")
                continue
            if self.is_hidden_or_system(path):
                errors.append(f"No se eliminó una carpeta oculta o del sistema: {path}")
                continue
            try:
                path.rmdir()
                removed.append(str(path))
            except OSError as error:
                errors.append(f"No se pudo eliminar {path}: {error}")
        if removed:
            self._record("empty_folders_deleted", "Eliminación de carpetas vacías", [], removed)
        return {"removed": removed, "errors": errors}

    @staticmethod
    def _file_date(path, date_kind):
        details = path.stat()
        if date_kind == "Creación":
            value = getattr(details, "st_birthtime", getattr(details, "st_ctime", None))
        else:
            value = details.st_mtime
        if value is None:
            return None
        try:
            return datetime.fromtimestamp(value)
        except (OverflowError, OSError, ValueError):
            return None

    @staticmethod
    def _file_category(path):
        ext = path.suffix.lower()
        categories = {
            "Documentos": {".doc", ".docx", ".odt", ".rtf", ".txt", ".ppt", ".pptx", ".odp"},
            "Imágenes": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".svg", ".heic"},
            "Videos": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm", ".mpeg", ".mpg"},
            "Audio": {".mp3", ".wav", ".aac", ".flac", ".ogg", ".m4a", ".wma"},
            "Excel": {".xls", ".xlsx", ".xlsm", ".ods", ".csv"},
            "PDF": {".pdf"},
            "Comprimidos": {".zip", ".rar", ".7z", ".tar", ".gz"},
        }
        for category, extensions in categories.items():
            if ext in extensions:
                return category
        return "Otros"

    @staticmethod
    def _unique_path(path, reserved):
        candidate = path
        index = 2
        while candidate.exists() or candidate.is_symlink() or str(candidate).casefold() in reserved:
            candidate = path.with_name(f"{path.stem} ({index}){path.suffix}")
            index += 1
        reserved.add(str(candidate).casefold())
        return candidate

    @staticmethod
    def _copy_exclusive(source, destination):
        created = False
        try:
            with source.open("rb") as input_stream:
                with destination.open("xb") as output_stream:
                    created = True
                    shutil.copyfileobj(input_stream, output_stream)
            shutil.copystat(source, destination)
        except OSError:
            if created:
                try:
                    destination.unlink()
                except FileNotFoundError:
                    pass
            raise

    def preview_organization(self, root, date_kind="Modificación", by_type=True,
                             cancel_event=None, progress=None):
        root = self.validate_root(root)
        errors = []
        items = []
        reserved = set()
        count = 0
        for source in self._walk(root, cancel_event, progress, skip_year_folders=True, errors=errors):
            self._check_cancel(cancel_event)
            try:
                dated = self._file_date(source, date_kind)
                year = str(dated.year) if dated else "Sin fecha identificada"
                month = MONTH_FOLDER_NAMES.get(dated.month, "Sin mes identificado") if dated else "Sin mes identificado"
                category = self._file_category(source) if by_type else None
                destination_dir = root / year
                destination_dir /= month
                if category:
                    destination_dir /= category
                destination = self._unique_path(destination_dir / source.name, reserved)
                items.append({
                    "source": str(source),
                    "destination": str(destination),
                    "size": source.stat().st_size,
                    "year": year,
                    "month": month,
                    "category": category or "",
                    "root": str(root),
                })
                count += 1
                if progress and count % 100 == 0:
                    progress(count, str(source))
            except OSError as error:
                errors.append(f"No se pudo analizar {source}: {error}")
        return {"items": items, "errors": errors, "count": count}

    def organize(self, items, backup_dir=None, cancel_event=None, progress=None):
        moved = []
        errors = []
        backup_root = Path(backup_dir).expanduser().resolve(strict=False) if backup_dir else None
        if backup_root:
            if self.is_protected_path(backup_root):
                raise ValueError("La copia de seguridad no puede estar en una carpeta protegida.")
            roots = {self._resolved(item["root"]) for item in items if item.get("root")}
            if any(backup_root == root or root in backup_root.parents for root in roots):
                raise ValueError("La copia de seguridad debe estar fuera de la carpeta de origen.")
            backup_root.mkdir(parents=True, exist_ok=True)
        try:
            for index, item in enumerate(items, 1):
                self._check_cancel(cancel_event)
                source = Path(item["source"]).absolute()
                destination = Path(item["destination"]).absolute()
                if self.is_protected_path(source) or self.is_protected_path(destination):
                    errors.append(f"Se omitió una ruta protegida: {source}")
                    continue
                if source.is_symlink():
                    errors.append(f"Se omitió un enlace simbólico: {source}")
                    continue
                if any(parent.is_symlink() for parent in destination.parents):
                    errors.append(f"Se omitió un destino bajo un enlace simbólico: {destination}")
                    continue
                if not source.is_file():
                    errors.append(f"El archivo ya no está disponible: {source}")
                    continue
                if destination.exists() or destination.is_symlink():
                    errors.append(f"El destino ya existe; no se sobrescribió: {destination}")
                    continue
                backup_path = None
                backup_created = False
                try:
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    if backup_root:
                        try:
                            relative = source.relative_to(Path(item["root"]).resolve()) if item.get("root") else Path(source.name)
                        except ValueError:
                            relative = Path(source.name)
                        backup_path = backup_root / relative
                        backup_path.parent.mkdir(parents=True, exist_ok=True)
                        if backup_path.exists():
                            backup_path = self._unique_path(backup_path, set())
                        self._copy_exclusive(source, backup_path)
                        backup_created = True
                    os.rename(source, destination)
                    moved.append({"source": str(source), "destination": str(destination),
                                  "backup": str(backup_path) if backup_path else None})
                except OSError as error:
                    if backup_created and backup_path and backup_path.exists():
                        try:
                            backup_path.unlink()
                        except OSError as cleanup_error:
                            errors.append(f"No se pudo limpiar la copia incompleta {backup_path}: {cleanup_error}")
                    errors.append(f"No se pudo organizar {source}: {error}")
                if progress:
                    progress(index, str(source))
        except InterruptedError:
            if moved:
                self._record("files_organized", "Organización cronológica", moved, [])
            raise
        if moved:
            self._record("files_organized", "Organización cronológica", moved, [])
        return {"moved": moved, "errors": errors}

    def undo_operation(self, operation_id):
        manifest_path = self.manifest_dir / f"{operation_id}.json"
        if not manifest_path.exists():
            raise ValueError("No se encontró el detalle necesario para deshacer esta operación.")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        restored = []
        errors = []
        if manifest["action"] == "files_organized":
            for item in reversed(manifest["items"]):
                source = Path(item["source"]).absolute()
                destination = Path(item["destination"]).absolute()
                if any(parent.is_symlink() for parent in source.parents):
                    errors.append(f"No se restauró bajo un enlace simbólico: {source}")
                    continue
                if any(parent.is_symlink() for parent in destination.parents):
                    errors.append(f"No se restauró desde un enlace simbólico: {destination}")
                    continue
                if self.is_protected_path(source) or self.is_protected_path(destination):
                    errors.append(f"No se restauró una ruta protegida: {source}")
                    continue
                if destination.is_symlink() or not destination.exists():
                    errors.append(f"No se encontró el archivo organizado: {destination}")
                    continue
                try:
                    source.parent.mkdir(parents=True, exist_ok=True)
                    target = source if not source.exists() else self._unique_path(source, set())
                    os.rename(destination, target)
                    restored.append(str(target))
                except OSError as error:
                    errors.append(f"No se pudo restaurar {destination}: {error}")
        elif manifest["action"] == "empty_folders_deleted":
            for value in manifest["paths"]:
                path = Path(value).absolute()
                if any(parent.is_symlink() for parent in path.parents) or self.is_protected_path(path):
                    errors.append(f"No se recreó una ruta protegida o redirigida: {path}")
                    continue
                try:
                    path.mkdir(parents=True, exist_ok=True)
                    restored.append(str(path))
                except OSError as error:
                    errors.append(f"No se pudo recrear {value}: {error}")
        if restored:
            self._append_log({
                "id": str(uuid.uuid4()),
                "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
                "action": "undo",
                "summary": f"Deshacer: {manifest['summary']}",
                "count": len(restored),
                "manifest": None,
                "undo_of": operation_id,
            })
        return {"restored": restored, "errors": errors}

    def _record(self, action, summary, items, paths):
        operation_id = str(uuid.uuid4())
        manifest = {"action": action, "summary": summary, "items": items, "paths": paths}
        manifest_path = self.manifest_dir / f"{operation_id}.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        self._append_log({
            "id": operation_id,
            "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
            "action": action,
            "summary": summary,
            "count": len(items) if items else len(paths),
            "manifest": str(manifest_path),
        })

    def _append_log(self, record):
        with self.log_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")

    def history(self):
        if not self.log_path.exists():
            return []
        records = []
        with self.log_path.open("r", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError as error:
                    raise ValueError(f"El historial está dañado en la línea {line_number}: {error}") from error
        return list(reversed(records))

    def latest_undoable_operation(self, action):
        records = self.history()
        restored_counts = {}
        for record in records:
            operation_id = record.get("undo_of")
            if record.get("action") == "undo" and operation_id:
                restored_counts[operation_id] = restored_counts.get(operation_id, 0) + int(
                    record.get("count", 0)
                )

        for record in records:
            if record.get("action") != action or not record.get("manifest"):
                continue
            try:
                operation_id = str(uuid.UUID(str(record.get("id", ""))))
                expected_count = int(record.get("count", 0))
            except (ValueError, TypeError, AttributeError):
                continue
            if restored_counts.get(operation_id, 0) >= expected_count:
                continue
            if (self.manifest_dir / f"{operation_id}.json").is_file():
                return record
        return None

    def delete_history(self, operation_id=None):
        records = self.history()
        if operation_id is None:
            removed = records
            remaining = []
        else:
            removed = [record for record in records if record.get("id") == operation_id]
            if not removed:
                raise ValueError("La operación seleccionada ya no existe en el historial.")
            remaining = [record for record in records if record.get("id") != operation_id]

        temporary_path = self.log_path.with_name(f"{self.log_path.name}.{uuid.uuid4().hex}.tmp")
        try:
            with temporary_path.open("x", encoding="utf-8") as stream:
                for record in reversed(remaining):
                    stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            os.replace(temporary_path, self.log_path)
        except OSError:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass
            raise

        warnings = []
        for record in removed:
            try:
                operation_uuid = uuid.UUID(str(record.get("id", "")))
            except (ValueError, AttributeError):
                continue
            manifest_path = self.manifest_dir / f"{operation_uuid}.json"
            try:
                manifest_path.unlink(missing_ok=True)
            except OSError as error:
                warnings.append(f"No se pudo borrar el detalle de {record.get('id')}: {error}")
        return {"removed": len(removed), "warnings": warnings}

    def search_files(self, root, name="", extension="", min_size=None, max_size=None,
                     date_from=None, date_to=None, cancel_event=None, progress=None):
        root = self.validate_root(root)
        results = []
        errors = []
        for path in self._walk(root, cancel_event, progress, errors=errors):
            self._check_cancel(cancel_event)
            try:
                details = path.stat()
                if name.casefold() not in path.name.casefold():
                    continue
                if extension and path.suffix.casefold() != extension.casefold():
                    continue
                if min_size is not None and details.st_size < min_size:
                    continue
                if max_size is not None and details.st_size > max_size:
                    continue
                modified = datetime.fromtimestamp(details.st_mtime)
                if date_from and modified.date() < date_from:
                    continue
                if date_to and modified.date() > date_to:
                    continue
                results.append({"path": str(path), "size": details.st_size,
                                "modified": modified.strftime("%Y-%m-%d %H:%M:%S")})
            except OSError as error:
                errors.append(f"No se pudo consultar {path}: {error}")
        return {"items": results, "errors": errors}

    def find_duplicates(self, root, cancel_event=None, progress=None):
        by_hash = {}
        errors = []
        for path in self._walk(root, cancel_event, progress, errors=errors):
            self._check_cancel(cancel_event)
            try:
                digest = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        self._check_cancel(cancel_event)
                        digest.update(chunk)
                by_hash.setdefault((path.stat().st_size, digest.hexdigest()), []).append(str(path))
            except OSError as error:
                errors.append(f"No se pudo calcular el hash de {path}: {error}")
        groups = [paths for paths in by_hash.values() if len(paths) > 1]
        return {"groups": groups, "duplicate_count": sum(len(group) for group in groups), "errors": errors}

    def folder_size(self, root, cancel_event=None, progress=None):
        root = self.validate_root(root)
        total = 0
        count = 0
        errors = []
        for path in self._walk(root, cancel_event, progress, errors=errors):
            self._check_cancel(cancel_event)
            try:
                total += path.stat().st_size
                count += 1
            except OSError as error:
                errors.append(f"No se pudo medir {path}: {error}")
        return {"bytes": total, "files": count, "errors": errors}

    @staticmethod
    def export_rows(path, rows, columns, excel=False):
        target = Path(path)
        if excel:
            try:
                from openpyxl import Workbook
            except ImportError as error:
                raise RuntimeError("Para exportar a Excel instale la dependencia openpyxl.") from error
            workbook = Workbook()
            sheet = workbook.active
            sheet.append(columns)
            for row in rows:
                sheet.append([row.get(column, "") for column in columns])
            workbook.save(target)
        else:
            with target.open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream)
                writer.writerow(columns)
                writer.writerows([row.get(column, "") for column in columns] for row in rows)
