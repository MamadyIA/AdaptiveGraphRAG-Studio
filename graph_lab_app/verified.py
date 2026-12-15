"""Read-only verification of the published inputs to Graph Lab."""

from dataclasses import dataclass
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
from threading import Lock


if os.name == 'nt':
    import ctypes
    from ctypes import wintypes
    import msvcrt

    class _FileBasicInfo(ctypes.Structure):
        _fields_ = [
            ('creation', ctypes.c_int64), ('access', ctypes.c_int64),
            ('write', ctypes.c_int64), ('change', ctypes.c_int64), ('attributes', wintypes.DWORD),
        ]

    _file_info = ctypes.WinDLL('kernel32', use_last_error=True).GetFileInformationByHandleEx
    _file_info.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    _file_info.restype = wintypes.BOOL

    def _file_stamp(path):
        with path.open('rb') as handle:
            descriptor = handle.fileno()
            stat = os.fstat(descriptor)
            basic = _FileBasicInfo()
            if not _file_info(msvcrt.get_osfhandle(descriptor), 0, ctypes.byref(basic), ctypes.sizeof(basic)):
                raise ctypes.WinError(ctypes.get_last_error())
        return stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size, basic.change
else:
    def _file_stamp(path):
        stat = path.stat()
        return stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size, stat.st_ctime_ns


class ResourceError(ValueError):
    """An asset could not be verified against its manifest."""


@dataclass(frozen=True)
class VerifiedResults:
    summary: dict
    digests: dict[str, str]


class ResultFiles:
    def __init__(self, directory, version, database, *, unpublished=()):
        self.directory = Path(directory)
        self.version = version
        self.database = database
        self.paths = tuple(self.directory / name for name in ('manifest.json', 'summary.json', database))
        self.unpublished = set(unpublished)
        self.lock = Lock()
        self.signature = None
        self.cached = None

    def _signature(self):
        return tuple(_file_stamp(path) for path in self.paths)

    def verified(self, validate):
        with self.lock:
            signature = self._signature()
            if signature == self.signature:
                return self.cached

            manifest_file, summary_file, database_file = self.paths
            manifest = json.loads(manifest_file.read_bytes())
            listed = manifest['files']
            public = {'summary.json', self.database}
            allowed = public | self.unpublished
            if manifest['version'] != self.version or not public <= listed.keys() <= allowed:
                raise ResourceError('Manifeste de résultats incompatible.')

            body = summary_file.read_bytes()
            with database_file.open('rb') as resource:
                digests = {'summary.json': sha256(body).hexdigest(),
                           self.database: file_digest(resource, 'sha256').hexdigest()}
            if any(digest != listed[name] for name, digest in digests.items()):
                raise ResourceError('Empreinte de ressource différente du manifeste.')

            summary = json.loads(body)
            validate(manifest, summary)
            if signature != self._signature():
                raise ResourceError('Les fichiers ont changé pendant leur vérification. Réessayez.')
            self.cached = VerifiedResults(summary, digests)
            self.signature = signature
            return self.cached
