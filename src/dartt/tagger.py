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
from typing import Dict, List

import dartt.config as config
from dartt.disc import AudioDisc, AudioTrack, VideoDisc, VideoTrack
import dartt.utils as utils

class Tagger(ABC):
    def __init__(
            self,
            Config: config.Config
    ):
        self._Config = Config

    @abstractmethod
    def tag(self, Track, Archiver, ArchiveTranscoder, Transcoder):
        pass

    @abstractmethod
    def tagDisc(self, Disc, Archiver, ArchiveTranscoder, Transcoder):
        pass

class AudioTagger(Tagger):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)

    @abstractmethod
    def getTagPath(
            self,
            Track: AudioTrack,
            Archiver,
            ArchiveTranscoder,
    ) -> Path:
        pass

    @abstractmethod
    def tag(
            self, Track: AudioTrack, Archiver, ArchiveTranscoder, Transcoder
    ) -> Path:
        pass

    @abstractmethod
    def tagDisc(
            self, Disc: AudioDisc, Archiver, ArchiveTranscoder, Transcoder,
    ) -> Path:
        pass

class VideoTagger(Tagger):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)

    @abstractmethod
    def getTagPath(
            self,
            Track: VideoTrack,
            Archiver,
            ArchiveTranscoder,
    ) -> Path:
        pass

    @abstractmethod
    def getTagDiscPath(
            self,
            Disc: VideoDisc,
            Archiver,
            ArchiveTranscoder,
    ) -> Path:
        pass

    @abstractmethod
    def tag(self,
            Track: VideoTrack,
            Archiver,
            ArchiveTranscoder,
            Transcoder,
    ) -> Path:
        pass

    @abstractmethod
    def tagDisc(self,
            Disc: VideoDisc,
            Archiver,
            ArchiveTranscoder,
            Transcoder,
    ) -> Path:
        pass


def readTagFile(TagPath: Path) -> Dict[str, str]:
    Tags = {}
    with open(TagPath, 'r') as TagFile:
        Key = None
        Value = ''
        for Line in TagFile:
            if '=' in Line:
                if Key:
                    Tags[Key.strip()] = Value.strip()
                    logging.debug(f'Found tag: {Key.strip()} = {Value.strip()}')
                Key, Value = Line.partition('=')[::2]
            else:
                Value += Line
        if Key:
            assert Value
            logging.debug(f'Found tag: {Key.strip()} = {Value.strip()}')
            Tags[Key.strip()] = Value.strip()
    return Tags

class MetaFlacTagger(AudioTagger):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)
        self.MetaFlac = Config.getAudioTaggerCommand()

    def getTagPath(
            self,
            Track: AudioTrack,
            Archiver,
            ArchiveTranscoder,
    ) -> Path:
        ArchivedPath = Archiver.getArchivedPath(Track, ArchiveTranscoder)
        return (ArchivedPath.parent /
                f'{utils.sanitizeFilename(Track.Title)}.tags')

    def getTagDiscPath(
            self,
            Disc: AudioDisc,
            Archiver,
            ArchiveTranscoder,
    ) -> Path:
        ArchivedPath = Archiver.getArchivedDiscPath(Disc, ArchiveTranscoder)

        Name = utils.sanitizeFilename(Disc.getTitle())
        if Disc.hasNumTitle():
            Name = utils.sanitizeFilename(Disc.getNumTitle())

        return (ArchivedPath.parent / f'{Name}.tags')

    def _doTag(
        self,
        AudioFile: Path,
        TagPath: Path,
        Tags: Dict[str, str]
    ):
        TagPath.parent.mkdir(parents=True, exist_ok=True)

        # Read existing tags.
        subprocess.run(
            [self.MetaFlac, f'--export-tags-to={TagPath}', str(AudioFile)]
        )

        ExistingTags = readTagFile(TagPath)

        # Set new tags.
        Args = map(
            lambda KVPair: (
                f'--set-tag={KVPair[0]}={KVPair[1]}'
                if KVPair[0] not in ExistingTags
                else None
            ),
            Tags.items()
        )

        Args = [Arg for Arg in Args if Arg]
        for Arg in Args:
            if Arg:
                logging.debug(f'Adding tag {Arg}')

        if Args:
            subprocess.run([self.MetaFlac] + Args + [str(AudioFile)])

        # Export existing and new tags.
        subprocess.run(
            [self.MetaFlac, f'--export-tags-to={TagPath}', str(AudioFile)]
        )

    def tag(self,
            Track: AudioTrack,
            Archiver,
            ArchiveTranscoder,
            Transcoder,
    ) -> Path:
        print(f'Tagging audio file {Track.Disc.Artists[0]}:' +
              f' {Track.Disc.Title}/{Track.Number:>02}. {Track.Title}')

        Tags = {
            'TITLE': f'{Track.Title}',
            'ALBUM': f'{Track.Disc.Title}',
            'TRACKNUMBER': f'{Track.Number}',
            'ARTIST': f'{Track.Artist}',
            'PERFORMER': f'{Track.Artist}',
        }

        TagPath = self.getTagPath(Track, Archiver, ArchiveTranscoder)

        TranscodedPath = Transcoder.getTranscodedPath(
            Track, Archiver, ArchiveTranscoder
        )

        self._doTag(TranscodedPath, TagPath, Tags)

        return TagPath

    def tagDisc(
        self,
        Disc: AudioDisc,
        Archiver,
        ArchiveTranscoder,
        Transcoder,
    ) -> Path:
        TagPath = self.getTagDiscPath(Disc, Archiver, ArchiveTranscoder)

        AudioFile = Transcoder.getTranscodedDiscPath(
            Disc, Archiver, ArchiveTranscoder
        )
        assert AudioFile.exists()

        CueFile = AudioFile.with_suffix('.cue')
        assert CueFile.exists()

        with open(CueFile, 'r') as Cue:
            Tags = {
                'CUESHEET': Cue.read().strip(),
            }

            self._doTag(AudioFile, TagPath, Tags)

        return TagPath

class NullVideoTagger(VideoTagger):
    def __init__(
            self,
            Config: config.Config
    ):
        super().__init__(Config)

    def getTagPath(
            self,
            Track: VideoTrack,
            Archiver,
            ArchiveTranscoder,
            Transcoder,
    ) -> Path:
        Base = (
            Path(self._Config.getTVArchiveDir()) if Track.Disc.isTV()
            else Path(self._Config.getMovieArchiveDir())
        )

        Name, Season = Track.Disc.getNameAndSeason()

        Result = (
            Base /
            f'{utils.sanitizeFilename(Name)}'
        )

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        Result = Result / f'Disc {Track.Disc.getNum()}' / f'{Track.Title}.tags'

        return Result

    def getTagDiscPath(
            self,
            Disc: VideoDisc,
            Archiver,
            ArchiveTranscoder,
    ) -> Path:
        ArchivedPath = Archiver.getArchivedDiscPath(Disc, ArchiveTranscoder)
        DiscName = f'Disc {Disc.getNum()}'
        return (ArchivedPath.parent /
                f'{utils.sanitizeFilename(DiscName)}.tags')

    def tag(self,
            Track: VideoTrack,
            Archiver,
            ArchiveTranscoder,
            Transcoder,
    ) -> Path:
        TagPath = self.getTagPath(
            Track, Archiver, ArchiveTranscoder, Transcoder
        )
        return TagPath

    def tagDisc(self,
            Disc: VideoDisc,
            Archiver,
            ArchiveTranscoder,
            Transcoder,
    ) -> Path:
        TagPath = self.getTagDiscPath(Disc, Archiver, ArchiveTranscoder)
        return TagPath

def createAudioTaggerFromType(Config: config.Config, TaggerType: str):
    if (TaggerType == 'metaflac'):
        return MetaFlacTagger(Config)

    raise RuntimeError(f'Unknown audio tagger {TaggerType}')

def createAudioTagger(Config: config.Config):
    return createAudioTaggerFromType(Config, Config.getAudioTaggerType())

def createVideoTaggerFromType(Config: config.Config, TaggerType: str):
    if (TaggerType == ''):
        return NullVideoTagger(Config)

    raise RuntimeError(f'Unknown video tagger {TaggerType}')

def createVideoTagger(Config: config.Config):
    return createVideoTaggerFromType(Config, Config.getVideoTaggerType())
