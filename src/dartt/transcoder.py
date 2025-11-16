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
import dartt.musicbrainz as mb
from pathlib import Path
import sh
import shutil
import subprocess
from tempfile import TemporaryDirectory
from typing import List

import dartt.config as config
from dartt.disc import AudioDisc, AudioTrack, VideoDisc, VideoTrack
import dartt.utils as utils

class Transcoder(ABC):
    def __init__(
            self,
            Config: config.Config,
    ):
        self._Config = Config

    @abstractmethod
    def getTranscodedPath(
            self, Track, RippedPath: Path, BasePath: Path
    ) -> Path:
        pass

    @abstractmethod
    def getTranscodedDiscPath(
            self, Disc, RippedPath: Path, BasePath: Path
    ) -> Path:
        pass

    @abstractmethod
    def transcode(self, Track, RippedPath: Path, BasePath: Path) -> Path:
        pass

    @abstractmethod
    def isLossless(self) -> bool:
        pass

    @abstractmethod
    def getFileExtension(self, ArchiverExtension) -> str:
        pass

class AudioTranscoder(Transcoder):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)

    @abstractmethod
    def getTranscodedPath(
            self, Track: AudioTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        pass

    @abstractmethod
    def getTranscodedDiscPath(
            self, Disc: AudioDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        pass

    @abstractmethod
    def transcode(
            self, Track: AudioTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        pass

    @abstractmethod
    def transcodeDisc(
            self, Disc: AudioDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        pass


class VideoTranscoder(Transcoder):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)

    @abstractmethod
    def getTranscodedPath(
            self, Track: VideoTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        pass

    @abstractmethod
    def getTranscodedDiscPath(
            self, Disc: VideoDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        pass

    @abstractmethod
    def transcode(
        self, Tracks: VideoTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        pass

    @abstractmethod
    def transcodeDisc(
        self, Disc: VideoDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        pass


class FlacTranscoder(AudioTranscoder):
    def __init__(
            self,
            Config: config.Config,
            TranscodeCommand: str,
    ):
        super().__init__(Config)
        self.Flac = TranscodeCommand
        self.Args = [ '--best' ]

    def getTranscodedPath(
            self, Track: AudioTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        # TODO: Make this configurable.

        Result = (
            BasePath /
            f'{utils.sanitizeFilename(Track.Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(Track.Disc.Title)}'
        )

        if Track.Disc.DiscNum:
            Result = Result / f'Disc {Track.Disc.DiscNumTitle}'

        return (
            Result / (f'{Track.Number:>02}. ' +
                      f'{utils.sanitizeFilename(Track.Title)}.flac')
        )

    def getTranscodedDiscPath(
            self, Disc: AudioDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        # TODO: Make this configurable.

        Result = (
            BasePath /
            f'{utils.sanitizeFilename(Disc.getArtists()[0])}' /
            f'{utils.sanitizeFilename(Disc.getTitle())}'
        )

        if Disc.hasNumTitle():
            Result = Result / f'Disc {Disc.getNumTitle()}'

        return Result.with_suffix('.flac')

    def transcode(
            self, Track: AudioTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        TranscodePath = self.getTranscodedPath(Track, RippedPath, BasePath)

        TranscodePath.parent.mkdir(parents=True, exist_ok=True)

        print(f'Transcoding audio file {Track.Disc.Artists[0]}: ' +
              f'{Track.Disc.Title}/{Track.Number:>02}. {Track.Title}')

        subprocess.run([self.Flac] + self.Args +
                       [RippedPath, '-o', TranscodePath])

        return TranscodePath

    def transcodeDisc(
            self, Disc: AudioDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        TranscodedPath = self.getTranscodedDiscPath(Disc, RippedPath, BasePath)

        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)

        print(f'Transcoding disc {RippedPath}')

        subprocess.run([self.Flac] + self.Args +
                       [RippedPath, '-o', TranscodedPath])

        return TranscodedPath

    def isLossless(self) -> bool:
        return True

    def getFileExtension(self, ArchiverExtension) -> str:
        return '.flac'


class LinkAudioTranscoder(AudioTranscoder):
    def __init__(
            self,
            Config: config.Config,
    ):
        super().__init__(Config)

    def getTranscodedPath(
            self, Track: AudioTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        # TODO: Make this configurable.
        Result = (
            BasePath /
            f'{utils.sanitizeFilename(Track.Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(Track.Disc.Title)}'
        )

        if Track.Disc.DiscNum:
            Result = Result / f'Disc {Track.Disc.DiscNum}'

        return (
            Result / (
                f'{Track.Number:>02}. ' +
                f'{utils.sanitizeFilename(Track.Title)}{RippedPath.suffix}'
            )
        )

    def getTranscodedDiscPath(
            self, Disc: AudioDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        # TODO: Make this configurable.
        Result = (
            BasePath /
            f'{utils.sanitizeFilename(Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(Disc.Title)}'
        )

        if Track.Disc.DiscNum:
            Result = Result / f'Disc {Disc.DiscNum}'

        RippedExt = RippedPath.suffix

        return Result.with_suffix(RippedExt)

    def transcode(
            self, Track: AudioTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        print(f'Transcoding audio file {Track.Disc.Artists[0]}: ' +
              f'{Track.Disc.Title}/{Track.Number:>02}. {Track.Title}')

        TranscodedPath = self.getTranscodedPath(Track, RippedPath, BasePath)
        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)
        print(f'  Linking {TranscodedPath} -> {RippedPath}')
        TranscodedPath.symlink_to(RippedPath)

        return TranscodedPath

    def transcodeDisc(
        self, Disc: VideoDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        print(f'Transcoding disc {RippedPath}')

        TranscodedPath = self.getTranscodedPath(Track, RippedPath, BasePath)
        print(f'  Linking {TranscodedPath} -> {RippedPath}')
        TranscodedPath.symlink_to(RippedPath)

        return TranscodedPath

    def isLossless(self) -> bool:
        return True

    def getFileExtension(self, ArchiverExtension) -> str:
        return ArchiverExtension


class CopyAudioTranscoder(AudioTranscoder):
    def __init__(
            self,
            Config: config.Config,
    ):
        super().__init__(Config)

    def getTranscodedPath(
            self, Track: AudioTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        # TODO: Make this configurable.
        Result = (
            BasePath /
            f'{utils.sanitizeFilename(Track.Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(Track.Disc.Title)}'
        )

        if Track.Disc.DiscNum:
            Result = Result / f'Disc {Track.Disc.DiscNum}'

        return (
            Result / (
                f'{Track.Number:>02}. ' +
                f'{utils.sanitizeFilename(Track.Title)}{RippedPath.suffix}'
            )
        )

    def getTranscodedDiscPath(
            self, Disc: AudioDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        # TODO: Make this configurable.
        Result = (
            BasePath /
            f'{utils.sanitizeFilename(Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(Disc.Title)}'
        )

        if Track.Disc.DiscNum:
            Result = Result / f'Disc {Disc.DiscNum}'

        RippedExt = RippedPath.suffix

        return Result.with_suffix(RippedExt)

    def transcode(
            self, Track: AudioTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        print(f'Transcoding audio file {Track.Disc.Artists[0]}: ' +
              f'{Track.Disc.Title}/{Track.Number:>02}. {Track.Title}')

        TranscodedPath = self.getTranscodedPath(Track, RippedPath, BasePath)
        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)
        print(f'  Copying {RippedPath} -> {TranscodedPath}')
        shutil.copy2(RippedPath, TranscodedPath)

        return TranscodedPath

    def transcodeDisc(
            self, Disc: VideoDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        print(f'Transcoding disc {RippedPath}')

        TranscodedPath = self.getTranscodedPath(Track, RippedPath, BasePath)
        print(f'  Copying {RippedPath} -> {TranscodedPath}')
        shutil.copy2(RippedPath, TranscodedPath)

        return TranscodedPath

    def isLossless(self) -> bool:
        return True

    def getFileExtension(self, ArchiverExtension) -> str:
        return ArchiverExtension


class LinkVideoTranscoder(VideoTranscoder):
    def __init__(
            self,
            Config: config.Config,
    ):
        super().__init__(Config)

    def getTranscodedPath(
            self, Track: VideoTrack, RippedPath:Path, BasePath: Path
    ) -> Path:
        # TODO: Make configurable.
        Name, Season = Track.Disc.getNameAndSeason()

        Result = (
            BasePath /
            f'{utils.sanitizeFilename(Name)}'
        )

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        # TODO: Get file extension from ripper.
        Result = Result / f'{Track.Title}{RippedPath.suffix}'

        return Result

    def getTranscodedDiscPath(
            self, Disc: VideoDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        # TODO: Make configurable.
        Name, Season = Disc.getNameAndSeason()

        Result = (
            BasePath /
            f'{utils.sanitizeFilename(Name)}'
        )

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        Result = (
            Result /
            f'Disc {Disc.getNum()}{RippedPath.suffix}'
        )

        return Result

    def transcode(
            self, Track: VideoTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        Name, Season = Track.Disc.getNameAndSeason()

        TranscodedPath = self.getTranscodedPath(Track, RippedPath, BasePath)

        print(
            f'Transcoding video file {Name}: {Season}, Track {Track.Title} '
            f'<- {TranscodedPath}'
        )

        assert RippedPath.exists()
        assert RippedPath.is_file()

        # Archive doesn't produce tracks, so copy from the ripped version.
        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)

        shutil.copy2(RippedPath, TranscodedPath)

        return TranscodedPath

    def transcodeDisc(
            self, Disc: VideoDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        Name, Season = Disc.getNameAndSeason()

        TranscodedPath = self.getTranscodedDiscPath(Disc, RippedPath, BasePath)

        print(
            f'Transcoding video file {Name}: {Season}, Disc {Disc.getNum()} '
            f'{RippedPath} <- {TranscodedPath}'
        )

        assert RippedPath.exists()

        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)
        print(f'  Linking {TranscodedPath} -> {RippedPath}')
        TranscodedPath.symlink_to(RippedPath)

        return TranscodedPath

    def isLossless(self) -> bool:
        return True

    def getFileExtension(self, ArchiverExtension) -> str:
        return ArchiverExtension


class CopyVideoTranscoder(VideoTranscoder):
    def __init__(
            self,
            Config: config.Config,
    ):
        super().__init__(Config)

    def getTranscodedPath(
            self, Track: VideoTrack, RippedPath: Path, BasePath: Path
    ):
        # TODO: Make configurable.
        Name, Season = Track.Disc.getNameAndSeason()

        Result = (
            BasePath /
            f'{utils.sanitizeFilename(Name)}'
        )

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        # TODO: Get file extension from ripper.
        Result = Result / f'{Track.Title}{RippedPath.suffix}'

        return Result

    def getTranscodedDiscPath(
            self, Disc: VideoDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        # TODO: Make configurable.
        Name, Season = Disc.getNameAndSeason()

        Result = BasePath / f'{utils.sanitizeFilename(Name)}'

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        Suffix = RippedPath.suffix

        Result = Result / f'Disc {Disc.getNum()}{Suffix}'

        return Result

    def transcode(
            self, Track: VideoTrack, RippedPath: Path, BasePath: Path
    ) -> Path:
        Name, Season = Track.Disc.getNameAndSeason()

        TranscodedPath = self.getTranscodedPath(Track, RippedPath, BasePath)

        print(
            f'Transcoding video file {Name}: {Season}, Track {Track.Title} '
            f'{RippedPath} -> {TranscodedPath}'
        )

        assert RippedPath.exists()
        assert RippedPath.is_file()

        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)

        shutil.copy2(RippedPath, TranscodedPath)

        return TranscodedPath

    def transcodeDisc(
            self, Disc: VideoDisc, RippedPath: Path, BasePath: Path
    ) -> Path:
        Name, Season = Disc.getNameAndSeason()

        TranscodedPath = self.getTranscodedDiscPath(Disc, RippedPath, BasePath)

        print(
            f'Transcoding video file {Name}: {Season}, Disc {Disc.getNum()} '
            f'-> {TranscodedPath}'
        )

        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)

        print(f'  Copying {RippedPath} -> {TranscodedPath}')
        if RippedPath.is_file():
            shutil.copy2(RippedPath, TranscodedPath)
        else:
            assert not TranscodedPath.exists()
            shutil.copytree(RippedPath, TranscodedPath)

        return TranscodedPath

    def isLossless(self) -> bool:
        return True

    def getFileExtension(self, ArchiverExtension) -> str:
        return ArchiverExtension


def createAudioTranscoderFromType(
        Config: config.Config, TranscoderType: str, TranscodeCommand: str
) -> AudioTranscoder:
    if (TranscoderType == 'flac'):
        return FlacTranscoder(Config, TranscodeCommand)
    elif (TranscoderType == 'ln'):
        return LinkAudioTranscoder(Config)
    elif (TranscoderType == 'cp'):
        return CopyAudioTranscoder(Config)

    raise RuntimeError(f'Unknown audio transcoder {TranscoderType}')

def createAudioArchiveTranscoder(Config: config.Config) -> AudioTranscoder:
    return createAudioTranscoderFromType(
        Config,
        Config.getAudioArchiveTranscoderType(),
        Config.getAudioArchiveTranscoderCommand(),
    )

def createAudioTranscoder(Config: config.Config) -> AudioTranscoder:
    return createAudioTranscoderFromType(
        Config,
        Config.getAudioTranscoderType(),
        Config.getAudioTranscoderCommand(),
    )

def createVideoTranscoderFromType(
        Config: config.Config, TranscoderType: str, TranscoderCommand: str
) -> VideoTranscoder:
    if (TranscoderType == 'ln'):
        return LinkVideoTranscoder(Config)
    elif (TranscoderType == 'cp'):
        return CopyVideoTranscoder(Config)

    raise RuntimeError(f'Unknown video transcoder {TranscoderType}')

def createVideoArchiveTranscoder(Config: config.Config) -> VideoTranscoder:
    return createVideoTranscoderFromType(
        Config,
        Config.getVideoArchiveTranscoderType(),
        Config.getVideoArchiveTranscoderCommand(),
    )

def createVideoTranscoder(Config: config.Config) -> VideoTranscoder:
    return createVideoTranscoderFromType(
        Config,
        Config.getVideoTranscoderType(),
        Config.getVideoTranscoderCommand(),
    )
