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
import dartt.disc as disc
import dartt.optical as optical
import dartt.utils as utils

class MakeMKVCon:
    def __init__(self, Config: config.Config, Command: str, TempDir: Path):
        self._Config = Config
        self._MakeMKVCon = Command
        self._TempDir = TempDir

    def backupFromDisc(
            self,
            Device: optical.OpticalDrive,
            Disc: disc.VideoDisc,
    ) -> Path:
        with chdir(self._TempDir):
            OutputDir = self._TempDir / 'backup'

            Cmd = [
                self._MakeMKVCon,
                f'backup',
                f'--decrypt',
                f'disc:{Device.path}',
                f'{OutputDir}',
            ]
            subprocess.run(Cmd)

            assert OutputDir.exists()
            assert OutputDir.is_dir()

            return OutputDir
