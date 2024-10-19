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
import logging
from pathlib import Path
import tomli_w
import tomllib

import dartt.audiocd as audiocd
import dartt.config as config
import dartt.disc as disc
import dartt.musicbrainz as mb

class Collection:
    def __init__(self, Config: config.Config, MBrainz: mb.MusicBrainz):
        self._Config = Config
        self._MB = MBrainz
        self._DiscCachePaths = [
            [DiscIDPath, DiscInfoPath]
            for DiscIDPath, DiscInfoPath in self._getAudioDiscCachePaths()
        ]
        self._AudioDiscCacheEntries = [
            [DiscID, DiscInfo]
            for DiscID, DiscInfo in self._getAudioDiscCacheEntries()
        ]
        self._AudioDiscs = [Disc for Disc in self._getAudioDiscs()]

    def _getAudioDiscCachePaths(self):
        AudioArchiveDir = Path(self._Config.getAudioArchiveDir())
        for Root, Dirs, Files in AudioArchiveDir.walk():
            DiscIDFile = None
            DiscInfoFile = None
            for File in Files:
                if File == "discid.toml":
                    assert not DiscIDFile, "Multiple discid files"
                    DiscIDFile = File
                elif File == "discinfo.toml":
                    assert not DiscInfoFile, "Multiple discinfo files"
                    DiscInfoFile = File

            DiscIDFile = Root / DiscIDFile if DiscIDFile else None
            DiscInfoFile = Root / DiscInfoFile if DiscInfoFile else None

            if DiscIDFile:
                logging.debug(f'Found discid cache file: {DiscIDFile}')
            if DiscInfoFile:
                logging.debug(f'Found discinfo cache file: {DiscInfoFile}')

            if DiscIDFile or DiscInfoFile:
                yield DiscIDFile, DiscInfoFile

    def _getAudioDiscCacheEntries(self):
        for DiscIDPath, DiscInfoPath in self._DiscCachePaths:
            DiscIDMap = None
            DiscInfoMap = None
            if DiscIDPath:
                with open(DiscIDPath, 'rb') as DiscIDFile:
                    DiscIDMap = tomllib.load(DiscIDFile)
            if DiscInfoPath:
                with open(DiscInfoPath, 'rb') as DiscInfoFile:
                    DiscInfoMap = tomllib.load(DiscInfoFile)

            DiscID = None
            DiscInfo = None
            if DiscIDMap:
                DiscID = mb.getDiscIDFromDict(DiscIDMap)
            if DiscInfoMap:
                DiscInfo = mb.getDiscInfoFromDict(DiscInfoMap)

            if DiscID or DiscInfo:
                yield DiscID, DiscInfo

    def _writeCacheEntry(self, DiscID, DiscIDPath, DiscInfo, DiscInfoPath):
        if DiscID and not DiscIDPath.exists():
            DiscIDPath.parent.mkdir(parents=True, exist_ok=True)
            DiscIDDict = mb.discIDToDict(DiscID)
            with open(DiscIDPath, 'wb') as OutFile:
                try:
                    tomli_w.dump(DiscIDDict, OutFile)
                except Exception as E:
                    logging.error(f'{E}')
                    logging.error(f'DiscID: {DiscIDDict}')
                    DiscIDPath.unlink(missing_ok=True)

        if DiscInfo and not DiscInfoPath.exists():
            DiscInfoPath.parent.mkdir(parents=True, exist_ok=True)
            DiscInfoDict = mb.discInfoToDict(DiscInfo)
            with open(DiscInfoPath, 'wb') as OutFile:
                try:
                    tomli_w.dump(DiscInfoDict, OutFile)
                except Exception as E:
                    logging.error(f'{E}')
                    logging.error(f'DiscInfo: {DiscInfoDict}')
                    DiscInfoPath.unlink(missing_ok=True)

    def _getAudioDiscs(self):
        for DiscID, DiscInfo in self._AudioDiscCacheEntries:
            assert DiscID, "Missing disc id"
            AudioCD = audiocd.AudioCD(DiscID, self._MB, DiscInfo)

            self._writeCacheEntry(
                AudioCD.getDiscID(), AudioCD.getDiscIDPath(self._Config),
                AudioCD.getDiscInfo(), AudioCD.getDiscInfoPath(self._Config)
            )

            yield AudioCD

    def getAudioDiscs(self):
        return self._AudioDiscs

    def addDisc(self, Disc: disc.Disc):
        if isinstance(Disc, audiocd.AudioCD):
            self._AudioDiscCacheEntries.append(
                [Disc.getDiscID(), Disc.getDiscInfo()]
            )
            self._AudioDiscs.append(Disc)
            self._DiscCachePaths.append(
                [
                    Disc.getDiscIDPath(self._Config),
                    Disc.getDiscInfoPath(self._Config)
                ]
            )

            DiscIDPath = Disc.getDiscIDPath(self._Config)
            DiscInfoPath = Disc.getDiscInfoPath(self._Config)

            self._writeCacheEntry(
                Disc.getDiscID(), DiscIDPath, Disc.getDiscInfo(), DiscInfoPath
            )

            assert DiscIDPath.exists()
            assert DiscInfoPath.exists()

            self._DiscCachePaths.append(
                [DiscIDPath, DiscInfoPath]
            )
