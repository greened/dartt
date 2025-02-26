# SPDX-FileCopyrightText: 2023-present David A. Greene <dag@obbligato.org>

# SPDX-License-Identifier: AGPL-3.0-or-later

# Copyright 2023 David A. Greene

# This file is part of dartt

# dartt is free software: you can redistribute it and/or modify it under the
# terms of the GNU Affero General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option) any
# later version.

# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

# You should have received a copy of the GNU Affero General Public License along
# with dartt. If not, see <https://www.gnu.org/licenses/>.

from abc import ABC, abstractmethod
from collections.abc import Iterable
from contextlib import chdir
import logging
from pathlib import Path
import sh
import shutil
import subprocess
from tempfile import  TemporaryDirectory
import time
from typing import List

import dartt.config as config
from dartt.disc import AudioDisc, AudioTrack, VideoDisc
import dartt.tagger as tagger
import dartt.transcoder as transcoder
import dartt.utils as utils

class Archiver(ABC):
    def __init__(
            self,
            Config: config.Config
    ):
        self._Config = Config

    @abstractmethod
    def archive(self, Disc):
        pass


class AudioArchiver(Archiver):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self._ArchivePath = Path(Config.getAudioArchiveDir())

    @abstractmethod
    def getArchivedPath(self, Disc: AudioDisc):
        pass

    @abstractmethod
    def archive(self, Disc:  AudioDisc) -> List[AudioTrack]:
        pass


class VideoArchiver(Archiver):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self._ArchivePath = Path(Config.getVideoArchiveDir())

    @abstractmethod
    def getArchivedPath(self, Disc: VideoDisc):
        pass

    @abstractmethod
    def archive(self, Disc: VideoDisc) -> Path:
        pass


class CDParanoiaArchiver(AudioArchiver):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self.CDParanoia = Config.getAudioArchiverCommand()
        self.ArchivePath = Path(Config.getAudioArchiveDir())
        self.Transcoder = transcoder.createAudioTranscoder(Config)
        self.Tagger = tagger.createAudioTagger(Config)

    def getArchivedPath(self, Disc: AudioDisc) -> Path:
        # TODO: Make configurable.
        Result = (
            Path(self._Config.getAudioArchiveDir()) /
            f'{utils.sanitizeFilename(Disc.getArtists()[0])}' /
            f'{utils.sanitizeFilename(Disc.getTitle())}'
        )

        if Disc.hasNum():
            Result = Result / Disc.getNumTitle()

        TranscoderExt = self.Transcoder.getFileExtension()

        return Result.with_suffix(
            TranscoderExt if self.Transcoder.isLossless() else '.wav'
        )

    def archive(self, Disc: AudioDisc) -> Path:
        logging.debug(
            f'Archiving disc: {Disc}'
        )
        ArchivedPath = self.getArchivedPath(Disc)

        with TemporaryDirectory() as TempDir:
            print(f'Archiving audio disc "{Disc.getTitle()}"')
            if Disc.hasNum():
                print(f'Disc {Disc.getNum()} {Disc.getNumTitle()}')
            if (ArchivedPath.exists() and not
                utils.yesno('Disc already archived, rip again')):
                return ArchivedPath

            RippedPath = Path(TempDir) / 'rip.wav'
            Cmd = [self.CDParanoia, '1-']
            Cmd.extend([str(RippedPath)])
            subprocess.run(Cmd)
            assert RippedPath.exists()
            if self.Transcoder.isLossless():
                self.Transcoder.transcodeDisc(ArchivedPath, RippedPath)
            else:
                ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(RippedPath, ArchivedPath)

        assert ArchivedPath.exists()

        CuePath = ArchivedPath.with_suffix('.cue')
        Disc.writeCue(CuePath, ArchivedPath)

        if self.Transcoder.isLossless():
            self.Tagger.tagDisc(ArchivedPath, CuePath)

        return ArchivedPath


def createAudioArchiver(Config: config.Config):
    if (Config.getAudioArchiverType() == 'cdparanoia'):
        return CDParanoiaArchiver(Config)

    raise RuntimeError(f'Unknown audio archiver {Config.getAudioArchiverType()}')
