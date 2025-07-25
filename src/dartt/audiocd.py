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
import discid
import logging
from pathlib import Path
from typing import List, Tuple

import dartt.config as config
import dartt.device as device
import dartt.musicbrainz as mb
import dartt.disc as disc
import dartt.ripper as ripper

class AudioCD(disc.AudioDisc):
    def __init__(
            self,
            DiscID: discid.Disc,
            Musicbrainz: mb.MusicBrainz,
            DiscInfo: mb.DiscInfo = None
    ):
        super().__init__()
        self._Musicbrainz = Musicbrainz

        logging.debug('Reading disc ID')
        self._DiscIDInfo = DiscID
        logging.debug(f'Done reading disc ID: {self._DiscIDInfo}')

        self._DiscInfo = DiscInfo
        if not self._DiscInfo:
            self._DiscInfo = self._Musicbrainz.getDiscInfo(self._DiscIDInfo)
        logging.debug(f'Disc info: {self._DiscInfo}')

    def getDiscID(self) -> discid.Disc:
        return self._DiscIDInfo

    def getDiscInfo(self) -> mb.DiscInfo:
        return self._DiscInfo

    def getTitle(self) -> str:
        return self._DiscInfo.Title

    def hasNum(self) -> bool:
        return self._DiscInfo.DiscNum != None

    def getNum(self) -> int:
        assert self.hasNum(), "No disc num"
        assert self.hasNumTitle(), "No disc num title"
        return self._DiscInfo.DiscNum

    def hasNumTitle(self) -> bool:
        return self._DiscInfo.DiscNumTitle != None

    def getNumTitle(self) -> int:
        assert self.hasNum(), "No disc num"
        assert self.hasNumTitle(), "No disc num title"
        return self._DiscInfo.DiscNumTitle

    def getArtists(self) -> List[str]:
        return self._DiscInfo.Artists

    def getTrackInfo(self) -> List[mb.TrackInfo]:
        return self._DiscInfo.Tracks

    def getDiscIDPath(self, Config: config.Config) -> Path:
        DiscIDDir = (
            Path(Config.getAudioArchiveDir()) /
            f'{self._DiscInfo.Artists[0]}' /
            f'{self._DiscInfo.Title}'
        )

        if self.hasNum():
            DiscIDDir = DiscIDDir / self.getNumTitle()

        return DiscIDDir / 'discid.toml'

    def getDiscInfoPath(self, Config: config.Config) -> Path:
        DiscInfoDir = (
            Path(Config.getAudioArchiveDir()) /
            f'{self._DiscInfo.Artists[0]}' /
            f'{self._DiscInfo.Title}'
        )

        if self.hasNum():
            DiscInfoDir = DiscInfoDir / self.getNumTitle()

        return DiscInfoDir / 'discinfo.toml'

    def writeCue(self, CueFile: Path, AudioFile: Path):
        DiscPerformer = ' '.join(self.getDiscInfo().Artists)
        DiscTitle = self.getTitle()
        if self.hasNum():
            DiscTitle += f' - {self.getNumTitle()}'

        CueFile.parent.mkdir(parents=True, exist_ok=True)

        FramesPerSecond = 75
        with open(CueFile, "w") as Cue:
            from importlib.metadata import version
            Cue.write(f'REM DISCID {self.getDiscID().id}\n')
            Cue.write(f'REM COMMENT "dartt {version("dartt")}"\n')
            Cue.write(f'CATALOG {self.getDiscID().mcn}\n')
            Cue.write(f'PERFORMER "{DiscPerformer}"\n')
            Cue.write(f'TITLE "{DiscTitle}"\n')
            Cue.write(f'FILE "{AudioFile}" WAVE\n')

            assert len(self.getTrackInfo()) == len(self.getDiscInfo().Offsets)

            for Track, Offset in zip(
                self.getTrackInfo(), self.getDiscInfo().Offsets
            ):
                Frames = Offset % FramesPerSecond
                Seconds = Offset // FramesPerSecond
                Minutes = Seconds // 60
                Seconds = Seconds % 60

                Cue.write(f'  TRACK {Track.Number:0>2} AUDIO\n')
                Cue.write(f'    TITLE "{Track.Title}"\n')
                Cue.write(f'    PERFORMER "{Track.Artist}"\n')
                Cue.write(
                    f'    INDEX "{Minutes:0>2}:{Seconds:0>2}:{Frames:0>2}"\n'
                )

    def rip(self, Config: config.Config) -> List[disc.AudioTrack]:
        if not self._DiscInfo:
            return None
        Ripper = ripper.createAudioRipper(Config)
        return Ripper.rip(self)

    def transcode(
            self, Config: config.Config
    ) -> List[Tuple[Path, Path, disc.AudioTrack]]:
        from dartt.transcoder import createAudioTranscoder

        Ripper = ripper.createAudioRipper(Config)
        Transcoder = createAudioTranscoder(Config)

        Result = list()

        for Track in self.getTrackInfo():
            ArchivedPath = Ripper.getArchivedPath(Track)
            if not ArchivedPath.exists():
                continue

            TranscodedPath = Transcoder.getTranscodedPath(Track)
            if not TranscodedPath.exists():
                TranscodePath = Transcoder.transcode(ArchivedPath, Track)
                assert TranscodePath.exists()
            Result.append(
                (ArchivedPath, TranscodedPath, disc.AudioTrack(Track))
            )

        return Result

    def tag(self, Config: config.Config) -> List[Tuple[
            Path, disc.AudioTrack
    ]]:
        from dartt.transcoder import createAudioTranscoder
        from dartt.tagger import createAudioTagger

        Ripper = ripper.createAudioRipper(Config)
        Transcoder = createAudioTranscoder(Config)
        Tagger = createAudioTagger(Config)

        Tracks = []

        for Track in self.getTrackInfo():
            ArchivedPath = Ripper.getArchivedPath(Track)
            if not ArchivedPath.exists():
                continue
            TranscodedPath = Transcoder.getTranscodedPath(Track)
            if not TranscodedPath.exists():
                continue

            TagPath = Tagger.getTagPath(ArchivedPath, Track)
            if not TagPath.exists():
                Result = Tagger.tag(ArchivedPath, TranscodedPath, Track)
                assert Result.exists()

            Tracks.append((TagPath, disc.AudioTrack(Track)))

        return Tracks

    def __repr__(self):
        Result = (
            f'ID: {self.getDiscID()}\nInfo: {self.getDiscInfo()}\n'
            f'Title: {self.getTitle()}\nArtists: {self.getArtists()}\n'
        )
        if self.hasNum():
            Result += f'DiscNumTitle: {self.getNumTitle()}\n'
        Result += f'Tracks: {self.getTrackInfo()}'
        return Result
