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

from __future__ import annotations

from abc import ABC, abstractmethod
import discid
import logging
from pathlib import Path
from typing import Optional, Tuple

import dartt.config as config
import dartt.musicbrainz as mb

class Track:
    def __init__(self):
        pass

class AudioTrack(Track):
    def __init__(self, TrackInfo: mb.TrackInfo):
        super().__init__()
        self._TrackInfo = TrackInfo

    @property
    def Disc(self) -> mb.DiscInfo:
        return self._TrackInfo.Disc

    @property
    def Number(self):
        return self._TrackInfo.Number

    @property
    def Title(self):
        return self._TrackInfo.Title

    @property
    def Artist(self):
        return self._TrackInfo.Artist

    def __repr__(self) -> str:
        return f'{self.Number}. {self.Title} - {self.Artist}'

class Disc(ABC):
    def __init__(self):
        pass

    @abstractmethod
    def isAudio(self):
        pass

    @abstractmethod
    def getArchiver(self, Config):
        pass

    @abstractmethod
    def getArchiveTranscoder(self, Config):
        pass

    @abstractmethod
    def getRipper(self, Config, TempDir: Path):
        pass

    @abstractmethod
    def getTranscoder(self, Config, TempDir: Path):
        pass

    @abstractmethod
    def getDiscInfoPath(self, Config: config.Config) -> Path:
        pass


class AudioDisc(Disc):
    def __init__(self):
        super().__init__()

    def isAudio(self):
        return True

    @abstractmethod
    def getTitle(self):
        pass

    @abstractmethod
    def getArtists(self):
        pass

    @abstractmethod
    def getTrackInfo(self):
        pass

    @abstractmethod
    def writeCue(self, CueFile: Path, AudioFile: Path):
        pass

class VideoTrack(Track):
    def __init__(
            self,
            Config: config.Config,
            Disc,
            Number: int,
            DiscSourceFile: str,
            RippedPath: Path
    ):
        self._Disc = Disc
        self._Number = Number
        self._DiscSourceFile = DiscSourceFile
        self._RippedPath = RippedPath

    @property
    def Disc(self):
        return self._Disc

    @property
    def Number(self) -> int:
        return self._Number

    @property
    def Title(self) -> str:
        return self._RippedPath.stem

    @property
    def SourceFile(self) -> str:
        return self._DiscSourceFile

    @SourceFile.setter
    def SourceFile(self, Value: str):
        self._DiscSourceFile = Value

    @property
    def RippedPath(self) -> Path:
        return self._RippedPath

    def __repr__(self) -> str:
        return (
            f'{self.Number}. {self.Title} ({self.RippedPath} {self.SourceFile})'
        )

    def __eq__(self, Other) -> bool:
        return (
            self.Disc == Other.Disc
            and self.Number == Other.Number
            and self.Title == Other.Title
            and self.SourceFile == Other.SourceFile
            and self.RippedPath == Other.RippedPath
        )


class VideoDisc(Disc):
    def __init__(self):
        super().__init__()
        self._Tracks = list()

    def isAudio(self):
        return False

    def getID(self) -> int:
        pass

    @abstractmethod
    def isTV(self) -> bool:
        pass

    @abstractmethod
    def getNameAndSeason(self) -> Tuple[str, Optional[str]]:
        pass

    @abstractmethod
    def getNum(self) -> int:
        pass

    @abstractmethod
    def getDiscInfo(self) -> dict:
        pass

    def getTracks(self) -> list[Tracks]:
        return self._Tracks

    def addTracks(self, Tracks: list[Tracks]):
        self._Tracks += Tracks
