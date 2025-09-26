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
from typing import Optional, Tuple

import dartt.archiver as archiver
import dartt.config as config
import dartt.disc as disc
import dartt.ripper as ripper
import dartt.tagger as tagger
import dartt.transcoder as transcoder
import dartt.utils as utils

class BluRay(disc.VideoDisc):
    def __init__(self, XMLDict: dict):
        super().__init__()
        self._XMLDict = XMLDict

    def _getLib(self) -> dict:
        return self._XMLDict.setdefault('disclib', dict())

    def _getInfo(self) -> dict:
        Lib = self._getLib()
        return Lib.setdefault('di:discinfo', dict())

    def _getTitle(self) -> dict:
        Info = self._getInfo()
        return Info.setdefault('di:title', dict())

    def _getName(self) -> Optional[str]:
        Title = self._getTitle()
        return Title.get('di:name', None)

    def getNameAndSeason(self) -> Tuple[str, Optional[str]]:
        '''Return the name and optional season titles for the disc'''

        Name = self._getName()

        if not Name:
            Name = utils.query('No name metadata found, enter disc name')
            self._getTitle()['di:name'] = Name

        # If there is some kind of separating punctuation followed by [Ss]eason,
        # assume it's a TV show and return just the name of the show.

        for Char in '-:;':
            Parts = Name.split(Char)
            if len(Parts) == 1:
                continue
            for Num, Part in enumerate(Parts[1:], start=1):
                if (Part.strip().startswith('Season') or
                    Part.strip().startswith('season')):
                    Name = Char.join(Parts[:Num])
                    Season = Char.join(Parts[Num:])
                    return (Name.strip(), Season.strip())

        return (Name.strip(), None)

    def getNum(self) -> int:
        Title = self._getTitle()
        SetNum = Title.get('di:setNumber', 1)
        return SetNum

    def isTV(self) -> bool:
        """Return whether the disc content is television."""
        Name, Season = self.getNameAndSeason()
        return Season is not None

    def getArchiver(self, Config: config.Config):
        Archiver = archiver.createVideoArchiver(Config)
        return Archiver

    def getArchiveTranscoder(self, Config: config.Config):
        Transcoder = transcoder.createVideoArchiveTranscoder(Config)
        return Transcoder

    def getRipper(self, Config: config.Config, TempDir: Path):
        Ripper = ripper.createVideoRipper(Config, TempDir)
        return Ripper

    def getTranscoder(self, Config: config.Config):
        Transcoder = transcoder.createVideoTranscoder(Config)
        return Transcoder

    def getTagger(self, Config: config.Config):
        Tagger = tagger.createVideoTagger(Config)
        return Tagger

    def getDiscInfo(self) -> dict:
        Name, Season = self.getNameAndSeason()
        Num = str(self.getNum())
        Tracks = self.getTracks()
        DiscInfo = {
            'type': 'bluray',
            'content': 'movie',
            'name': Name,
            'num': Num,
            'tracks': Tracks,
        }

        if Season:
            DiscInfo['season'] = Season
            DiscInfo['content'] = 'tv'

        return DiscInfo

    def getDiscInfoPath(self, Config: config.Config) -> Path:
        # TODO: Make configurable.
        Name, Season = self.getNameAndSeason()

        Base = (
            Path(Config.getTVArchiveDir()) if self.isTV()
            else Path(Config.getMovieArchiveDir())
        )
        Result = Base / f'{utils.sanitizeFilename(Name)}'

        if Season:
            Result = Result / f'{utils.sanitizeFilename(Season)}'

        Result = Result / f'Disc {self.getNum()}.info'

        return Result / 'discinfo.toml'


def getBluRayXMLFromDiscInfoDict(DiscInfoMap: dict) -> dict:
    """Return a BluRay-like XML info file from a disc info dictionary.  The XML
    will not be exactly the same as the original, as whitespace is trimmed and
    the name/season separator is chosen arbitrarily to be a semicolon.

    :param DiscInfoMap: The disc info dictionary
    :returns: An XML similar to that from the original BluRay

    """
    assert DiscInfoMap['type'] == 'bluray'

    Name = DiscInfoMap['name']
    Season = DiscInfoMap.get('season')

    if Season:
        Name += f' ; {Season}'

    XML = {
        'disclib': {
            'di:discinfo': {
                'di:title': {
                    'di:name': Name,
                    'di:setNumber': DiscInfoMap['num']
                },
            },
        },
    }
    return XML
