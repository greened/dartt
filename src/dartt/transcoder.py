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
import subprocess
from tempfile import  TemporaryDirectory
from typing import List

import dartt.config as config
from dartt.disc import AudioDisc, AudioTrack
import dartt.ripper as ripper
import dartt.utils as utils

class Transcoder(ABC):
    def __init__(
            self,
            Config: config.Config
    ):
        self._Config = Config

    @abstractmethod
    def getTranscodedPath(self, Track: AudioTrack):
        pass

    @abstractmethod
    def transcode(self, Track):
        pass

    @abstractmethod
    def isLossless(self) -> bool:
        pass

    @abstractmethod
    def getFileExtension(self) -> str:
        pass

class AudioTranscoder(Transcoder):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)

    @abstractmethod
    def transcode(self, RippedPath: Path, Track: AudioTrack) -> Path:
        pass

    @abstractmethod
    def transcodeDisc(self, TranscodedPath: Path, RippedPath: Path) -> Path:
        pass

class VideoTranscoder(Transcoder):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)

class FlacTranscoder(AudioTranscoder):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self.Flac = Config.getAudioTranscoderCommand()
        self.Args = [ '--best' ]

    def getTranscodedPath(self, Track: AudioTrack):
        # TODO: Make this configurable.
        Result = (
            Path(self._Config.getAudioTranscodeDir()) /
            f'{utils.sanitizeFilename(Track.Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(Track.Disc.Title)}'
        )

        if Track.Disc.DiscNum:
            Result = Result / f'Disc {Track.Disc.DiscNum}'

        return (
            Result / (f'{Track.Number:>02}. ' +
                      f'{utils.sanitizeFilename(Track.Title)}.flac')
        )

    def transcode(self, RippedPath: Path, Track: AudioTrack) -> Path:
        TranscodePath = self.getTranscodedPath(Track)

        TranscodePath.parent.mkdir(parents=True, exist_ok=True)

        print(f'Transcoding audio file {Track.Disc.Artists[0]}: ' +
              f'{Track.Disc.Title}/{Track.Number:>02}. {Track.Title}')

        subprocess.run([self.Flac] + self.Args +
                       [RippedPath, '-o', TranscodePath])

        return TranscodePath

    def transcodeDisc(
        self,
        TranscodedPath: Path,
        RippedPath: Path,
    ) -> Path:
        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)

        print(f'Transcoding audio file {RippedPath}')

        subprocess.run([self.Flac] + self.Args +
                       [RippedPath, '-o', TranscodedPath])

        return TranscodedPath

    def isLossless(self) -> bool:
        return True

    def getFileExtension(self) -> str:
        return '.flac'

def createAudioTranscoder(Config: config.Config) -> AudioTranscoder:
    if (Config.getAudioTranscoderType() == 'flac'):
        return FlacTranscoder(Config)

    raise RuntimeError(f'Unknown audio transcoder {Config.getAudioTranscoderType()}')
