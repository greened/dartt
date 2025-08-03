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


class DDArchiver(VideoArchiver):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self._DD = Config.getVideoArchiverCommand()
        self._ArchivePath = Path(Config.getVideoArchiveDir())

    def getArchivedPath(self, Disc) -> Path:
        # TODO: Make configurable.
        Name, Season = Disc.getNameAndSeason()

        Result = self._ArchivePath / f'{utils.sanitizeFilename(Name)}'

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        Result = Result / f'Disc {Disc.getNum()}.iso'

        return Result

    def archive(self, Disc: VideoDisc) -> Path:
        with TemporaryDirectory() as TempDir:
            with chdir(TempDir):
                ArchivedPath = self.getArchivedPath(Disc)
                if (ArchivedPath.exists() and not
                    utils.yesno('Disc already archived, rip again')):
                    return None

                Num512ByteSectors = int(
                    utils.captureCommand(
                        f'/sbin/blockdev --getsz {Disc.getDevicePath()}'
                    )
                )

                BlockSize = int(
                    utils.captureCommand(
                        f'/sbin/blockdev --getbsz {Disc.getDevicePath()}'
                    )
                )

                NumBytes = Num512ByteSectors * 512

                assert NumBytes % BlockSize == 0

                NumBlocks = NumBytes // BlockSize

                ArchivedPath.parent.mkdir(parents=True, exist_ok=True)

                Cmd = [
                    self._DD,
                    f'if={Disc.getDevicePath()}',
                    f'of={str(ArchivedPath)}',
                    f'bs={BlockSize}',
                    f'count={NumBlocks}',
                    'status=progress'
                ]
                subprocess.run(Cmd)

                assert ArchivedPath.exists()

                return ArchivedPath


class MakeMKVConArchiver(VideoArchiver):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self._MakeMKVCon = Config.getVideoArchiverCommand()
        self._ArchivePath = Path(Config.getVideoArchiveDir())
        self._ArchiveMode = Config.getVideoArchiveMode()
        if self._ArchiveMode == 'iso':
            self._Xorrisofs = Config.getXorrisofsCommand()

    def getArchivedPath(self, Disc) -> Path:
        # TODO: Make configurable.
        Name, Season = Disc.getNameAndSeason()

        Result = self._ArchivePath / f'{utils.sanitizeFilename(Name)}'

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        if self._ArchiveMode == 'iso':
            Result = Result / f'Disc {Disc.getNum()}.iso'
        else:
            Result = Result / f'Disc {Disc.getNum()}'

        return Result

    def archive(self, Disc: VideoDisc) -> Path:
        with TemporaryDirectory() as TempDir:
            with chdir(TempDir):
                ArchivedPath = self.getArchivedPath(Disc)
                if ArchivedPath.exists():
                    if not utils.yesno('Disc already archived, archive again'):
                        return None

                    if ArchivedPath.is_dir():
                        shutil.rmtree(ArchivedPath)
                    else:
                        ArchivedPath.unlink()

                ArchivedPath.parent.mkdir(parents=True, exist_ok=True)

                OutputDir = Path(TempDir) / 'backup'

                Cmd = [
                    self._MakeMKVCon,
                    f'backup',
                    f'--decrypt',
                    f'disc:{Disc.getDevicePath()}',
                    f'{OutputDir}',
                ]
                subprocess.run(Cmd)

                assert OutputDir.exists()
                assert OutputDir.is_dir()

                if self._ArchiveMode == 'directory':
                    shutil.copytree(OutputDir, ArchivedPath, symlinks=True)
                    assert ArchivedPath.exists()
                    assert ArchivedPath.is_dir()
                    assert (ArchivedPath / 'BDMV').exists()
                    assert (ArchivedPath / 'BDMV').is_dir()
                    assert (ArchivedPath / 'CERTIFICATE').exists()
                    assert (ArchivedPath / 'CERTIFICATE').is_dir()
                    assert (ArchivedPath / 'MAKEMKV').exists()
                    assert (ArchivedPath / 'MAKEMKV').is_dir()

                    return ArchivedPath

                assert self._ArchiveMode == 'iso'

                ISOPath = Path(TempDir) / 'backup.iso'
                Cmd = [
                    self._Xorrisofs,
                    '-o',
                    str(ISOPath),
                    str(OutputDir),
                ]
                subprocess.run(Cmd)

                assert ISOPath.exists()
                assert ISOPath.is_file()

                shutil.copy(ISOPath, ArchivedPath)

                assert ArchivedPath.exists()
                assert ArchivedPath.is_file()

                return ArchivedPath


def createAudioArchiver(Config: config.Config):
    if (Config.getAudioArchiverType() == 'cdparanoia'):
        return CDParanoiaArchiver(Config)

    raise RuntimeError(f'Unknown audio archiver {Config.getAudioArchiverType()}')


def createVideoArchiver(Config: config.Config):
    if (Config.getVideoArchiverType() == 'dd'):
        return DDArchiver(Config)
    elif (Config.getVideoArchiverType() == 'makemkvcon'):
        return MakeMKVConArchiver(Config)

    raise RuntimeError(f'Unknown video archiver {Config.getVideoArchiverType()}')
