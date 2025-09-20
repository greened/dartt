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

import dartt.config as config
import dartt.device as device
import dartt.disc as disc
import dartt.disc as disc
import dartt.ripper as ripper

class DVD(disc.VideoDisc):
    def __init__(self):
        super().__init__()

    def getID(self) -> str:
        # TODO
        return ''

    def getNameAndSeason(self) -> Tuple[str, Optional[str]]:
        # TODO
        return ('', None)

    def getNum(self) -> int:
        # TODO
        return 0

    def isTV(self) -> bool:
        # TODO
        return False

    def getArchiver(self, Config: config.Config):
        Archiver = ripper.createVideoArchiver(Config)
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
        return dict()

    def getDiscInfoPath(self, Config: config.Config) -> Path:
        return Path()
