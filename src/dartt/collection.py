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
from pathlib import Path
import tomllib

import dartt.audiocd as audiocd
import dartt.config as config
import dartt.disc as disc
import dartt.musicbrainz as mb

class Collection:
    def __init__(self, Config: config.Config, MBrainz: mb.MusicBrainz):
        self._Config = Config
        self._MB = MBrainz
        self._DiscIDPaths = [DiscIDPath
                             for DiscIDPath in self._getAudioDiscIDPaths()]
        self._AudioDiscIDs = [DiscID for DiscID in self._getAudioDiscIDs()]
        self._AudioDiscs = [Disc for Disc in self._getAudioDiscs()]

    def _getAudioDiscIDPaths(self):
        AudioArchiveDir = Path(self._Config.getAudioArchiveDir())
        for Root, Dirs, Files in AudioArchiveDir.walk():
            for File in Files:
                if File == "discid.toml":
                    yield Root / File

    def _getAudioDiscIDs(self):
        for DiscIDPath in self._DiscIDPaths:
            with open(DiscIDPath, 'rb') as DiscIDFile:
                DiscIDMap = tomllib.load(DiscIDFile)
            DiscID = audiocd.getDiscIDFromDict(DiscIDMap)
            yield DiscID

    def _getAudioDiscs(self):
        for DiscID in self._AudioDiscIDs:
            yield audiocd.AudioCD(DiscID, self._MB)

    def getAudioDiscs(self):
        return self._AudioDiscs

    def addDisc(self, Disc: disc.Disc):
        if isinstance(Disc, audiocd.AudioCD):
            self._AudioDiscIDs.append(Disc.getDiscID)
