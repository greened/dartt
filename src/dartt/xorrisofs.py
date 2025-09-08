from contextlib import chdir
import getpass
import logging
from pathlib import Path
import pyudev
import shutil
import subprocess
import time
from typing import List, Optional, Tuple

import dartt.config as config
from dartt.disc import AudioDisc, AudioTrack
import dartt.utils as utils

class Xorrisofs:
    def __init__(self, Config: config.Config, Command: str, TempDir: Path):
        self._Config = Config
        self._Xorrisofs = Command
        self._TempDir = TempDir

    def createFrom(
            self,
            Dir: Path,
            Ext = '.iso'
    ) -> Path:
        ISOPath = self._TempDir / f'backup{Ext}'

        # Copy files to the image.
        Cmd = [
            self._Xorrisofs,
            '-iso-level',
            '4',
            '-o',
            str(ISOPath),
            str(Dir),
        ]
        subprocess.run(Cmd)

        assert ISOPath.exists()
        assert ISOPath.is_file()

        return ISOPath
