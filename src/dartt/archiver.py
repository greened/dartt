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

from dartt.cdparanoia import CDParanoia
import dartt.config as config
from dartt.disc import AudioDisc, AudioTrack, VideoDisc
import dartt.optical as optical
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
    def getFileExtension(
            self, ArchiveTranscoder, RipperOnly=False
    ):
        """Return the file extension of the archive.  If RipperOnly is True,
        return the ripper file extension.

        :param ArchiveTranscoder: The transcoder in use for archiving.
        :param RipperOnly: Whether to ignore the transcoder and return the
                           ripper's file extension.
        :returns: The file extension created used by the transcoder if the
                  transcoder is lossless and RipperOnly=False, otherwise the
                  ripper's file extension.

        """
        pass

    @abstractmethod
    def getArchivedPath(
            self,
            Track: AudioTrack,
            ArchiveTranscoder,
    ) -> Path:
        """Return the path to the archive.

        :param Track: The audio track to archive.
        :param ArchiveTranscoder: The transcoder in use for archiving.
        :returns: The path to the archive.

        """
        pass

    @abstractmethod
    def getArchivedDiscPath(
            self,
            Disc: AudioDisc,
            ArchiveTranscoder,
    ) -> Path:
        """Return the path to the archive.

        :param Disc: The audio disc to archive.
        :param ArchiveTranscoder: The transcoder in use for archving.
        :returns: The path to the archive.

        """
        pass

    @abstractmethod
    def archive(
            self,
            Device: optical.OpticalDrive,
            Disc: AudioDisc,
            TempPath: Path,
            ArchiveTranscoder,
            Tagger,
    ) -> List[Tuple[AudioTrack, Path]]:
        """Archive all the tracks of a disc individually.

        :param Disc: The audio disc to archive.
        :param ArchiveTranscoder: The transcoder in use for archiving.
        :param Tagger: The tagger in use.
        :returns: A list of (track, path) tuples for each archived track.

        """
        pass

    @abstractmethod
    def archiveDisc(
            self,
            Device: optical.OpticalDrive,
            Disc: AudioDisc,
            TempPath: Path,
            ArchiveTranscoder,
            Tagger,
    ) -> Path:
        """Archive a disc as one audio file.

        :param Disc: The audio disc to archive.
        :param ArchiveTranscoder: The transcoder in use for archiving.
        :param Tagger: The tagger in use.
        :returns: A path to the archive.

        """
        pass


class VideoArchiver(Archiver):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self._ArchivePath = Path(Config.getVideoArchiveDir())

    @abstractmethod
    def getArchivedPath(
            self, Disc: AudioDisc, ArchiveTranscoder
    ) -> Path:
        """Return the path to the archive.

        :param Disc: The video disc to archive.
        :param ArchiveTranscoder: The transcoder in use for archiving.
        :returns: The path to the archive.

        """
        pass

    @abstractmethod
    def getFileExtension(
            self, ArchiveTranscoder
    ):
        """Return the file extension of the archive.

        :param ArchiveTranscoder: The transcoder in use for archiving.
        :returns: The file extension created used by the transcoder.

        """
        pass

    @abstractmethod
    def archive(
            self,
            Device: optical.OpticalDrive,
            Disc: VideoDisc,
            TempPath: Path,
            ArchiveTranscoder,
            Tagger,
    ) -> List[Tuple[VideoDisc, Path]]:
        """Archive a disc.

        :param Disc: The video disc to archive.
        :param ArchiveTranscoder: The transcoder in use for archving.
        :param Tagger: The tagger in use.
        :returns: A path to the archive.

        """
        pass


class CDParanoiaArchiver(AudioArchiver):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self._ArchivePath = Path(Config.getAudioArchiveDir())
        self._ExtraArgs = Config.getAudioRipperArgs()

    def getFileExtension(
            self, ArchiveTranscoder, RipperOnly=False
    ):
        RipperExt = '.wav'

        if '-f' in self._ExtraArgs:
            RipperExt = '.aiff'

        if RipperOnly:
            return RipperExt

        TranscoderExt = ArchiveTranscoder.getFileExtension(
            self, ArchiveTranscoder
        )

        return TranscoderExt if ArchiveTranscoder.isLossless() else RipperExt

    def getArchivedPath(
            self, Track: AudioTrack, ArchiveTranscoder
    ) -> Path:
        # TODO: Make configurable.
        Result = (
            self._ArchivePath /
            f'{utils.sanitizeFilename(Track.Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(Track.Disc.Title)}'
        )

        if Track.Disc.DiscNum:
            Result = Result / Track.Disc.DiscNumTitle

        TranscoderExt = ArchiveTranscoder.getFileExtension(
            self, ArchiveTranscoder
        )

        RipperExt = '.wav'

        if '-f' in self._ExtraArgs:
            RipperExt = '.aiff'

        Ext = TranscoderExt if ArchiveTranscoder.isLossless() else RipperExt

        return (
            Result /
            f'{Track.Number:>02}. {utils.sanitizeFilename(Track.Title)}{Ext}'
        )

    def getArchivedDiscPath(
            self, Disc: AudioDisc, ArchiveTranscoder
    ) -> Path:
        # TODO: Make configurable.
        Result = (
            self._ArchivePath /
            f'{utils.sanitizeFilename(Disc.getArtists()[0])}' /
            f'{utils.sanitizeFilename(Disc.getTitle())}'
        )

        if Disc.hasNumTitle():
            Result = Result / Disc.getNumTitle()

        TranscoderExt = ArchiveTranscoder.getFileExtension(
            self, ArchiveTranscoder
        )

        RipperExt = '.wav'

        if '-f' in self._ExtraArgs:
            RipperExt = '.aiff'

        Ext = TranscoderExt if ArchiveTranscoder.isLossless() else RipperExt

        return Result.with_suffix(Ext)

    def archive(
            self,
            Device: optical.OpticalDrive,
            Disc: AudioDisc,
            TempPath: Path,
            ArchiveTranscoder,
            Tagger,
    ) -> List[Tuple[AudioTrack, Path]]:
        logging.debug(
            f'Archiving disc tracks: {Disc}'
        )
        with TemporaryDirectory(dir=TempPath) as TempDir:
            TracksToRip = []
            for TrackInfo in Disc.getTrackInfo():
                ArchivedPath = self.getArchivedPath(
                    AudioTrack(TrackInfo), ArchiveTranscoder
                )
                if (not ArchivedPath.exists() or
                    utils.yesno('Track already archived, rip again')):
                    TracksToRip.append(AudioTrack(TrackInfo))

            MyCDParanoia = CDParanoia(
                self._Config,
                self._Config.getAudioArchiverCommand(),
                Path(TempDir),
            )

            RippedTracks = MyCDParanoia.rip(Disc, TracksToRip)

            ArchivedTracks = list()
            if ArchiveTranscoder.isLossless():
                for RippedTrack, RippedPath in RippedTracks:
                    assert RippedPath.exists()
                    ArchivedPath = ArchiveTranscoder.transcode(
                        RippedTrack, RippedPath, self, ArchiveTranscoder
                    )
                    assert ArchivedPath.exists()
                    ArchivedTracks.append((RippedTrack, ArchivedPath))
                    Tagger.tag(
                        RippedTrack, self, ArchiveTranscoder, ArchiveTranscoder
                    )
            else:
                for RippedTrack, RippedPath in RippedTracks:
                    assert RippedPath.exists()
                    ArchivedPath = self.getArchivedPath(
                        RippedTrack, ArchiveTranscoder
                    )
                    assert not ArchivedPath.exists()
                    ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(RippedPath, ArchivedPath)
                    assert ArchivedPath.exists()
                    ArchivedTracks.append((RippedTrack, ArchivedPath))

            return ArchivedTracks

    def archiveDisc(
            self,
            Disc: AudioDisc,
            TempPath: Path,
            ArchiveTranscoder,
            Tagger,
    ) -> Optional[Path]:
        logging.debug(
            f'Archiving disc: {Disc}'
        )
        with TemporaryDirectory(dir=TempPath) as TempDir:
            MyCDParanoia = CDParanoia(
                self._Config, self._Config.getAudioArchiverCommand(),
                Path(TempDir)
            )

            ArchivedPath = self.getArchivedDiscPath(Disc, ArchiveTranscoder)
            if (ArchivedPath.exists() and not
                utils.yesno('Disc already archived, rip again')):
                return None

            RippedPath = MyCDParanoia.ripDisc(Disc)

            assert RippedPath.exists()

            if ArchiveTranscoder.isLossless():
                ArchivedPath = ArchiveTranscoder.transcodeDisc(
                    Disc, RippedPath, self, ArchiveTranscoder
                )
            else:
                ArchivedPath = self.getArchivedDiscPath(Disc, ArchiveTranscoder)
                ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(RippedPath, ArchivedPath)

            assert ArchivedPath.exists()

            CuePath = ArchivedPath.with_suffix('.cue')
            Disc.writeCue(CuePath, ArchivedPath)

            if ArchiveTranscoder.isLossless():
                Tagger.tagDisc(ArchivedPath, CuePath)

            return ArchivedPath


class DDArchiver(VideoArchiver):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self._DD = Config.getVideoArchiverCommand()
        self._ArchivePath = Path(Config.getVideoArchiveDir())

    def getFileExtension(
            self, ArchiveTranscoder
    ):
        return '.isx'

    def getArchivedPath(
            self, Disc: AudioDisc, ArchiveTranscoder
    ) -> Path:
        # TODO: Make configurable.
        Name, Season = Disc.getNameAndSeason()

        Result = self._ArchivePath / f'{utils.sanitizeFilename(Name)}'

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        Result = (
            Result /
            f'Disc {Disc.getNum()}{self.getFileExtension(ArchiveTranscoder)}'
        )

        return Result

    def archive(
            self,
            Device: optical.OpticalDrive,
            Disc: VideoDisc,
            TempPath: Path,
            ArchiveTranscoder,
            Tagger,
    ) -> List[Tuple[VideoDisc, Path]]:
        with TemporaryDirectory(dir=TempPath) as TempDir:
            with chdir(TempDir):
                ArchivedPath = self.getArchivedPath(Disc, ArchiveTranscoder)
                if (ArchivedPath.exists() and not
                    utils.yesno('Disc already archived, rip again')):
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

                ArchivedPath.parent.mkdir(parents=True, exist_ok=True)

                Cmd = [
                    self._DD,
                    f'if={Device.path}',
                    f'of={str(ArchivedPath)}',
                    f'bs={BlockSize}',
                    f'count={NumBlocks}',
                    'status=progress'
                ]
                subprocess.run(Cmd)

                assert ArchivedPath.exists()

                return [(Disc, ArchivedPath)]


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

    def getFileExtension(
            self, ArchiveTranscoder
    ):
        if self._ArchiveMode == 'iso':
            return '.iso'

        assert self._ArchiveMode == 'directory'
        return ''

    def getArchivedPath(
            self, Disc: VideoDisc, ArchiveTranscoder
    ) -> Path:
        # TODO: Make configurable.
        Name, Season = Disc.getNameAndSeason()

        Result = self._ArchivePath / f'{utils.sanitizeFilename(Name)}'

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        Result = (
            Result /
            f'Disc {Disc.getNum()}{self.getFileExtension(ArchiveTranscoder)}'
        )

        return Result

    def archive(
            self,
            Device: optical.OpticalDrive,
            Disc: VideoDisc,
            TempPath: Path,
            ArchiveTranscoder,
            Tagger,
    ) -> List[Tuple[VideoDisc, Path]]:
        with TemporaryDirectory(dir=TempPath) as TempDir:
            with chdir(TempDir):
                ArchivedPath = self.getArchivedPath(Disc, ArchiveTranscoder)
                if ArchivedPath.exists():
                    if not utils.yesno('Disc already archived, archive again'):
                        return []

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
                    f'disc:{Device.path}',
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

                    return [(Disc, ArchivedPath)]

                assert self._ArchiveMode == 'iso'

                ISOPath = Path(TempDir) / 'backup.iso'
                Cmd = [
                    self._Xorrisofs,
                    '-iso-level',
                    '4',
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

                return [(Disc, ArchivedPath)]


def createAudioArchiverFromType(Config: config.Config, ArchiverType: str):
    if (ArchiverType == 'cdparanoia'):
        return CDParanoiaArchiver(Config)

    raise RuntimeError(f'Unknown audio archiver {Config.getAudioArchiverType()}')


def createAudioArchiver(Config: config.Config):
    return createAudioArchiverFromType(Config, Config.getAudioArchiverType())


def createVideoArchiverFromType(Config: config.Config, ArchiverType: str):
    if (ArchiverType == 'dd'):
        return DDArchiver(Config)
    elif (ArchiverType == 'makemkvcon'):
        return MakeMKVConArchiver(Config)

    raise RuntimeError(f'Unknown video archiver {Config.getVideoArchiverType()}')


def createVideoArchiver(Config: config.Config):
    return createVideoArchiverFromType(Config, Config.getVideoArchiverType())
