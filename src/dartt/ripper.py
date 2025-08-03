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
import dartt.utils as utils

class Ripper(ABC):
    def __init__(
            self,
            Config: config.Config
    ):
        self._Config = Config

    @abstractmethod
    def rip(self, Disc):
        pass

class AudioRipper(Ripper):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self._ArchivePath = Path(Config.getAudioArchiveDir())
        self._Delay = Config.getAudioRipperDelay()

    @abstractmethod
    def getRippedPath(self, TempDir: Path, Track: AudioTrack):
        pass

    @abstractmethod
    def getArchivedPath(self, Track: AudioTrack):
        pass

    def rip(self, Disc:  AudioDisc) -> List[AudioTrack]:
        pass

class VideoRipper(Ripper):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self._ArchivePath = Path(Config.getVideoArchiveDir())

class CDParanoiaRipper(AudioRipper):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self.CDParanoia = Config.getAudioRipperCommand()
        self.ArchivePath = Path(Config.getAudioArchiveDir())
        self.ExtraArgs = Config.getAudioRipperArgs()

    def getRippedPath(self, TempDir: Path, Track: AudioTrack):
        RippedPath = TempDir / f'track{Track.Number:>02}.cdda.wav'
        if '-f' in self.ExtraArgs:
            RippedPath = RippedPath.with_suffix('.aiff')
        return RippedPath

    def getArchivedPath(self, Track: AudioTrack):
        # TODO: Make configurable.
        Result = (
            Path(self._Config.getAudioArchiveDir()) /
            f'{utils.sanitizeFilename(Track.Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(Track.Disc.Title)}'
        )

        if Track.Disc.DiscNum:
            Result = Result / Track.Disc.DiscNumTitle

        Result = (
            Result /
            f'{Track.Number:>02}. {utils.sanitizeFilename(Track.Title)}.wav'
        )

        if '-f' in self.ExtraArgs:
            Result = Result.with_suffix('.aiff')

        return Result

    def rip(self, Disc: AudioDisc) -> List[AudioTrack]:
        logging.debug(
            f'Ripping disc: {Disc}'
        )
        logging.debug(
            f'Ripping tracks: {Disc.getTrackInfo()}'
        )

        with TemporaryDirectory() as TempDir:
            TracksToRip = []
            with chdir(TempDir):
                print(f'Ripping audio disc "{Disc.getTitle()}"')
                if Disc.hasNum():
                    print(f'Disc {Disc.getNum()}')
                RipAll = True
                for TrackInfo in Disc.getTrackInfo():
                    print(f'Track {TrackInfo.Number:>02}: {TrackInfo.Title}')
                    ArchivedPath = self.getArchivedPath(TrackInfo)
                    if (not ArchivedPath.exists() or
                        utils.yesno('Track already ripped, rip again')):
                        TracksToRip.append(TrackInfo)
                    else:
                        RipAll = False

                if RipAll:
                    print('Ripping all tracks')
                    TracksToRip = Disc.getTrackInfo()

                if RipAll and self._Delay == 0:
                    Cmd = [self.CDParanoia]
                    Cmd += self.ExtraArgs
                    Cmd.append('--batch')
                    subprocess.run(Cmd)
                else:
                    for TrackInfo in TracksToRip:
                        time.sleep(self._Delay)
                        print(
                            f'Ripping {TrackInfo.Number:>02}: {TrackInfo.Title}'
                        )
                        RippedPath = self.getRippedPath(
                            Path(TempDir), TrackInfo
                        )
                        Cmd = [self.CDParanoia]
                        Cmd += self.ExtraArgs
                        Cmd += [ str(TrackInfo.Number), str(RippedPath) ]
                        subprocess.run(Cmd)


            Tracks = []
            logging.debug(
                f'Processing tracks: {Disc.getTrackInfo()}'
            )
            for TrackInfo in Disc.getTrackInfo():
                # TODO: Make this configurable.
                RippedPath = self.getRippedPath(Path(TempDir), TrackInfo)
                TrackPath = self.getArchivedPath(TrackInfo)
                TrackPath.parent.mkdir(parents=True, exist_ok=True)

                logging.debug(
                    f'RippedPath: {RippedPath} Exists: {RippedPath.exists()}'
                )

                if RippedPath.exists():
                    shutil.move(RippedPath, TrackPath)
                    logging.debug(
                        f'TrackPath: {TrackPath} Exists: {TrackPath.exists()}'
                    )
                    print(f'Ripped {TrackPath}')
                    Tracks.append(AudioTrack(TrackInfo))

        return Tracks


class MakeMKVConRipper(VideoRipper):
    def __init__(
            self, Config: config.Config
    ):
        super().__init__(Config)
        self._Config = Config
        self._MakeMKVCon = Config.getVideoRipperCommand()
        self._RipMode = Config.getVideoRipMode()
        if self._RipMode == 'iso':
            self._Xorrisofs = Config.getXorrisofsCommand()

    def getRippedPath(self, TempDir) -> Path:
        RippedPath = TempDir / f'rip'

        if self._RipMode == 'iso':
            return RippedPath.with_suffix('.iso')

        assert self._RipMode == 'directory'
        return RippedPath

    def getArchivedPath(self, Disc) -> Path:
        # TODO: Make configurable.
        Name, Season = Disc.getNameAndSeason()

        Result = self._ArchivePath / f'{utils.sanitizeFilename(Name)}'

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        if self._RipMode == 'iso':
            Result = Result / f'Disc {Disc.getNum()}.iso'
        else:
            assert self._RipMode == 'directory'
            Result = Result / f'Disc {Disc.getNum()}'

        return Result

    def rip(self, Disc: VideoDisc):
        with TemporaryDirectory() as TempDir:
            with chdir(TempDir):
                ArchivedPath = self.getArchivedPath(Disc)
                if ArchivedPath.exists():
                    if not utils.yesno('Disc already ripped, rip again'):
                        return []

                    if ArchivedPath.is_dir():
                        shutil.rmtree(ArchivedPath)
                    else:
                        ArchivedPath.unlink()

                ArchivedPath.parent.mkdir(parents=True, exist_ok=True)

                RippedPath = self.getRippedPath(Path(TempDir))

                Cmd = [
                    self._MakeMKVCon,
                    f'backup',
                    f'--decrypt',
                    f'disc:{Disc.getDevicePath()}',
                    f'{RippedPath}',
                ]
                subprocess.run(Cmd)

                assert RippedPath.exists()
                assert RippedPath.is_dir()
                assert (RippedPath / 'BDMV').exists()
                assert (RippedPath / 'BDMV').is_dir()
                assert (RippedPath / 'CERTIFICATE').exists()
                assert (RippedPath / 'CERTIFICATE').is_dir()
                assert (RippedPath / 'MAKEMKV').exists()
                assert (RippedPath / 'MAKEMKV').is_dir()

                if not self._RipMode == 'iso':
                    shutil.copytree(RippedPath, ArchivedPath, symlinks=True)
                    assert ArchivedPath.exists()
                    assert ArchivedPath.is_dir()
                    assert (ArchivedPath / 'BDMV').exists()
                    assert (ArchivedPath / 'BDMV').is_dir()
                    assert (ArchivedPath / 'CERTIFICATE').exists()
                    assert (ArchivedPath / 'CERTIFICATE').is_dir()
                    assert (ArchivedPath / 'MAKEMKV').exists()
                    assert (ArchivedPath / 'MAKEMKV').is_dir()

                    return [Disc]

                assert self._RipMode == 'iso'

                DirPath = RippedPath.with_suffix('')
                assert str(RippedPath) != str(DirPath)

                # Move name.iso to name.
                shutil.move(RippedPath, DirPath)

                Cmd = [
                    self._Xorrisofs,
                    '-o',
                    str(RippedPath),
                    str(DirPath),
                ]
                subprocess.run(Cmd)

                assert RippedPath.exists()
                assert RippedPath.is_file()

                shutil.move(RippedPath, ArchivedPath)

                assert ArchivedPath.exists()
                assert ArchivedPath.is_file()

                return [Disc]


class DDRipper(VideoRipper):
    def __init__(
            self, Config: config.Config
    ):
        super().__init__(Config)
        self._Config = Config
        self._DD = Config.getVideoRipperCommand()
        self._ArchivePath = Path(Config.getVideoArchiveDir())

    def getRippedPath(self, TempDir) -> Path:
        RippedPath = TempDir / f'disc.iso'
        return RippedPath

    def getArchivedPath(self, Disc) -> Path:
        # TODO: Make configurable.
        Name, Season = Disc.getNameAndSeason()

        Result = self._ArchivePath / f'{utils.sanitizeFilename(Name)}'

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        Result = Result / f'Disc {Disc.getNum()}.iso'

        return Result

    def rip(self, Disc: VideoDisc):
        with TemporaryDirectory() as TempDir:
            with chdir(TempDir):
                ArchivedPath = self.getArchivedPath(Disc)
                if (ArchivedPath.exists() and not
                    utils.yesno('Disc already ripped, rip again')):
                    return []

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

                RippedPath = self.getRippedPath(Path(TempDir))
                Cmd = [
                    self._DD,
                    f'if={Disc.getDevicePath()}',
                    f'of={str(RippedPath)}',
                    f'bs={BlockSize}',
                    f'count={NumBlocks}',
                    'status=progress'
                ]
                subprocess.run(Cmd)

                assert RippedPath.exists()

                ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(RippedPath, ArchivedPath)

                return [Disc]


def createAudioRipper(Config: config.Config):
    if (Config.getAudioRipperType() == 'cdparanoia'):
        return CDParanoiaRipper(Config)

    raise RuntimeError(f'Unknown audio ripper {Config.getAudioRipperType()}')


def createVideoRipper(Config: config.Config):
    if (Config.getAudioRipperType() == 'dd'):
        return DDRipper(Config)
    elif (Config.getAudioRipperType() == 'makemkvcon'):
        return MakeMKVConRipper(Config)

    raise RuntimeError(f'Unknown video ripper {Config.getVideoRipperType()}')
