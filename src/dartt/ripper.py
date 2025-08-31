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
from typing import List, Optional, Tuple

from dartt.archiver import AudioArchiver, VideoArchiver
from dartt.cdparanoia import CDParanoia
import dartt.config as config
from dartt.disc import AudioDisc, AudioTrack, VideoDisc
from dartt.optical import OpticalDrive
from dartt.transcoder import AudioTranscoder, VideoTranscoder
import dartt.utils as utils

class Ripper(ABC):
    def __init__(
            self,
            Config: config.Config
    ):
        self._Config = Config


class AudioRipper(Ripper):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)

    @abstractmethod
    def getRippedPath(
            self,
            Track: AudioTrack,
            Archiver: VideoArchiver,
            ArchiveTranscoder: VideoTranscoder,
    ):
        """Get the path to the ripped file.

        :param Track: The audio track to rip.
        :returns: The path to the ripped file.
        """
        pass

    @abstractmethod
    def rip(
            self,
            Device: OpticalDrive,
            Disc: AudioDisc,
            Archiver: AudioArchiver,
            ArchiveTranscoder: AudioTranscoder,
    ) -> List[Tuple[AudioTrack, Path]]:
        """Rip an audio disc.

        :param Disc: The disc to rip.
        :param Archiver: The archiver in use.
        :param ArchiveTranscoder: The transcoder in use for archving.
        :returns: A list of (track, path) tuples for each ripped track.
        """
        pass


class VideoRipper(Ripper):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)

    @abstractmethod
    def getRippedPath(
            self,
            Disc: VideoDisc,
            Archiver: VideoArchiver,
            ArchiveTranscoder: VideoTranscoder,
    ) -> Path:
        """Get the path to the ripped file.

        :param Disc: The video disc to rip.
        :param Archiver: The archiver in use.
        :param ArchiveTranscoder: The transcoder in use for archving.
        :returns: The path to the ripped file.
        """
        pass

    @abstractmethod
    def rip(
            self,
            Device: OpticalDrive,
            Disc: VideoDisc,
            Archiver: VideoArchiver,
            ArchiveTranscoder: VideoTranscoder,
    ) -> List[Tuple[VideoDisc, Path]]:
        """Rip an audio disc.

        :param Disc: The disc to rip.
        :param Archiver: The archiver in use.
        :param ArchiveTranscoder: The transcoder in use for archving.
        :returns: A list of (track, path) tuples for each ripped track.
        """
        pass


class CDParanoiaRipper(AudioRipper):
    def __init__(
            self, Config: config.Config, TempDir: Path
    ):
        super().__init__(Config)
        self._CDParanoia = CDParanoia(
            Config, Config.getAudioRipperCommand(), TempDir
        )

    def getRippedPath(
            self,
            Track: AudioTrack,
            Archiver: AudioArchiver,
            ArchiveTranscoder: AudioTranscoder,
    ):
        return self._CDParanoia.getRippedPath(Track)

    def rip(
            self,
            Device: OpticalDrive,
            Disc: AudioDisc,
            Archiver: AudioArchiver,
            ArchiveTranscoder: AudioTranscoder,
    ) -> List[Tuple[AudioTrack, Path]]:
        TracksToRip = []
        for TrackInfo in Disc.getTrackInfo():
            print(f'Ripping track ')
            ArchivedPath = Archiver.getArchivedPath(
                AudioTrack(TrackInfo), ArchiveTranscoder
            )
            if not ArchivedPath.exists():
                TracksToRip.append(AudioTrack(TrackInfo))

        return self._CDParanoia.rip(Disc, TracksToRip)

    def ripDisc(
            self,
            Device: OpticalDrive,
            Disc: AudioDisc,
            Archiver: AudioArchiver,
            ArchiveTranscoder: AudioTranscoder,
    ) -> Optional[Path]:
        return self._CDParanoia.ripDisc(Disc)


class LinkAudioRipper(VideoRipper):
    def __init__(
            self, Config: config.Config, TempDir: Path
    ):
        super().__init__(Config)
        self._Config = Config
        self._TempDir = TempDir

    def getRippedPath(
            self,
            Track: AudioTrack,
            Archiver: AudioArchiver,
            ArchiveTranscoder: AudioTranscoder,
    ) -> Path:
        ArchivedPath = Archiver.getArchivedPath(Track, ArchiveTranscoder)
        RippedPath = self._TempDir / ArchivedPath.name
        return RippedPath

    def rip(
            self,
            Device: OpticalDrive,
            Disc: AudioDisc,
            Archiver: AudioArchiver,
            ArchiveTranscoder: AudioTranscoder,
    ) -> List[Tuple[AudioTrack, Path]]:
        Tracks = list()
        for TrackInfo in Disc.getTrackInfo():
            ArchivedPath = Archiver.getArchivedPath(
                AudioTrack(TrackInfo), ArchiveTranscoder
            )
            assert ArchivedPath.exists()

            RippedPath = self.getRippedPath(
                AudioTrack(TrackInfo), Archiver, ArchiveTranscoder
            )
            RippedPath.symlink_to(ArchivedPath)

            Tracks.append((AudioTrack(TrackInfo), RippedPath))

        return Tracks


class MakeMKVConRipper(VideoRipper):
    def __init__(
            self, Config: config.Config, TempDir: Path
    ):
        super().__init__(Config)
        self._Config = Config
        self._MakeMKVCon = Config.getVideoRipperCommand()
        self._RipMode = Config.getVideoRipMode()
        if self._RipMode == 'iso':
            self._Xorrisofs = Config.getXorrisofsCommand()
        self._TempDir = TempDir

    def getRippedPath(
            self,
            Disc: VideoDisc,
            Archiver: VideoArchiver,
            ArchiveTranscoder: VideoTranscoder,
    ) -> Path:
        RippedPath = self._TempDir / f'rip'

        if self._RipMode == 'iso':
            return RippedPath.with_suffix('.iso')

        assert self._RipMode == 'directory'
        return RippedPath

    def rip(
            self,
            Device: OpticalDrive,
            Disc: VideoDisc,
            Archiver: VideoArchiver,
            ArchiveTranscoder: VideoTranscoder
    ) -> List[Tuple[VideoDisc, Path]]:
        with chdir(self._TempDir):
            ArchivedPath = Archiver.getArchivedPath(Disc, ArchiveTranscoder)
            if ArchivedPath.exists():
                if not utils.yesno('Disc already ripped, rip again'):
                    return []

                if ArchivedPath.is_dir():
                    shutil.rmtree(ArchivedPath)
                else:
                    ArchivedPath.unlink()

            ArchivedPath.parent.mkdir(parents=True, exist_ok=True)

            MakeMKVOutput = self._TempDir / 'backup_dir'
            Cmd = [
                self._MakeMKVCon,
                f'backup',
                f'--decrypt',
                f'disc:{Device.path}',
                f'{MakeMKVOutput}',
            ]
            subprocess.run(Cmd)

            assert MakeMKVOutput.exists()
            assert MakeMKVOutput.is_dir()
            assert (MakeMKVOutput / 'BDMV').exists()
            assert (MakeMKVOutput / 'BDMV').is_dir()
            assert (MakeMKVOutput / 'CERTIFICATE').exists()
            assert (MakeMKVOutput / 'CERTIFICATE').is_dir()
            assert (MakeMKVOutput / 'MAKEMKV').exists()
            assert (MakeMKVOutput / 'MAKEMKV').is_dir()

            RippedPath = self.getRippedPath(Disc, Archiver, ArchiveTranscoder)

            if not self._RipMode == 'iso':
                shutil.copytree(MakeMKVOutput, RippedPath, symlinks=True)
                assert RippedPath.exists()
                assert RippedPath.is_dir()
                assert (RippedPath / 'BDMV').exists()
                assert (RippedPath / 'BDMV').is_dir()
                assert (RippedPath / 'CERTIFICATE').exists()
                assert (RippedPath / 'CERTIFICATE').is_dir()
                assert (RippedPath / 'MAKEMKV').exists()
                assert (RippedPath / 'MAKEMKV').is_dir()

                return [(Disc, RippedPath)]

            assert self._RipMode == 'iso'

            assert str(RippedPath) != str(MakeMKVOutput)

            Cmd = [
                self._Xorrisofs,
                '-iso-level',
                '4',
                '-o',
                str(RippedPath),
                str(MakeMKVOutput),
            ]
            subprocess.run(Cmd)

            assert RippedPath.exists()
            assert RippedPath.is_file()

            return [(Disc, RippedPath)]


class DDRipper(VideoRipper):
    def __init__(
            self, Config: config.Config, TempDir: Path
    ):
        super().__init__(Config)
        self._Config = Config
        self._DD = Config.getVideoRipperCommand()
        self._TempDir = TempDir

    def getRippedPath(
            self,
            Disc: VideoDisc,
            Archiver: VideoArchiver,
            ArchiveTranscoder: VideoTranscoder,
    ) -> Path:
        RippedPath = self._TempDir / f'disc.isx'
        return RippedPath

    def rip(
            self,
            Device: OpticalDrive,
            Disc: VideoDisc,
            Archiver: VideoArchiver,
            ArchiveTranscoder: VideoTranscoder,
    ) -> List[Tuple[VideoDisc, Path]]:
        with chdir(self._TempDir):
            ArchivedPath = Archiver.getArchivedPath(Disc, ArchiveTranscoder)
            if (ArchivedPath.exists() and not
                utils.yesno('Disc already ripped, rip again')):
                return []

            Num512ByteSectors = int(
                utils.captureCommand(
                    f'/sbin/blockdev --getsz {Device.path}'
                )
            )

            BlockSize = int(
                utils.captureCommand(
                    f'/sbin/blockdev --getbsz {Device.path}'
                )
            )

            NumBytes = Num512ByteSectors * 512

            assert NumBytes % BlockSize == 0

            NumBlocks = NumBytes // BlockSize

            RippedPath = self.getRippedPath(Disc, Archiver, ArchiveTranscoder)

            Cmd = [
                self._DD,
                f'if={Device.path}',
                f'of={str(RippedPath)}',
                f'bs={BlockSize}',
                f'count={NumBlocks}',
                'status=progress'
            ]
            subprocess.run(Cmd)

            assert RippedPath.exists()

            return [(Disc, RippedPath)]


class LinkVideoRipper(VideoRipper):
    def __init__(
            self, Config: config.Config, TempDir: Path
    ):
        super().__init__(Config)
        self._Config = Config
        self._TempDir = TempDir

    def getRippedPath(
            self,
            Disc: VideoDisc,
            Archiver: VideoArchiver,
            ArchiveTranscoder: VideoTranscoder,
    ) -> Path:
        ArchivedPath = Archiver.getArchivedPath(Disc, ArchiveTranscoder)
        RippedPath = self._TempDir / ArchivedPath.name
        return RippedPath

    def rip(
            self,
            Device: OpticalDrive,
            Disc: VideoDisc,
            Archiver: VideoArchiver,
            ArchiveTranscoder: VideoTranscoder,
    ) -> List[Tuple[VideoDisc, Path]]:
        ArchivedPath = Archiver.getArchivedPath(Disc, ArchiveTranscoder)
        assert ArchivedPath.exists()

        RippedPath = self.getRippedPath(
            Disc, Archiver, ArchiveTranscoder
        )

        RippedPath.symlink_to(ArchivedPath)

        return [(Disc, RippedPath)]


def createAudioRipperFromType(
        Config: config.Config, RipperType: str, TempDir: Path
):
    if (RipperType == 'cdparanoia'):
        return CDParanoiaRipper(Config, TempDir)
    elif (RipperType == 'ln'):
        return LinkAudioRipper(Config, TempDir)

    raise RuntimeError(f'Unknown audio ripper {RipperType}')


def createAudioRipper(Config: config.Config, TempDir: Path):
    return createAudioRipperFromType(
        Config, Config.getAudioRipperType(), TempDir
    )


def createVideoRipperFromType(
        Config: config.Config, RipperType: str, TempDir: Path
):
    if (RipperType == 'dd'):
        return DDRipper(Config, TempDir)
    elif (RipperType == 'makemkvcon'):
        return MakeMKVConRipper(Config, TempDir)
    elif (RipperType == 'ln'):
        return LinkVideoRipper(Config, TempDir)

    raise RuntimeError(f'Unknown video ripper {Config.getVideoRipperType()}')


def createVideoRipper(Config: config.Config, TempDir: Path):
    return createVideoRipperFromType(
        Config, Config.getVideoRipperType(), TempDir
    )
