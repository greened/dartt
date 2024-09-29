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
import tomli_w
from typing import List

import dartt.config as config
import dartt.device as device
import dartt.musicbrainz as mb
import dartt.disc as disc
import dartt.ripper as ripper

def discIDToDict(DiscID: discid.Disc):
    DiscIDDict = {
        'id': DiscID.id,
        'freedb_id': DiscID.freedb_id,
        'submission_url': DiscID.submission_url,
        'toc_string': DiscID.toc_string,
        'first_track_num': DiscID.first_track_num,
        'last_track_num': DiscID.last_track_num,
        'sectors': DiscID.sectors,
        'mcn': DiscID.mcn or '',
        'tracks': [
            {
                'number': Track.number,
                'offset': Track.offset,
                'sectors': Track.sectors,
                'seconds': Track.seconds,
                'isrc': Track.isrc or '',
            } for Track in DiscID.tracks
        ],
    }
    return DiscIDDict

def getDiscIDFromDict(Info: dict):
    return discid.put(
        Info['first_track_num'],
        Info['last_track_num'],
        Info['sectors'],
        [Track['offset'] for Track in Info['tracks']]
    )

class AudioCD(disc.AudioDisc):
    def __init__(self, DiscID: discid.Disc, Musicbrainz: mb.MusicBrainz):
        super().__init__()
        self._Musicbrainz = Musicbrainz

        logging.debug('Reading disc ID')
        self._DiscIDInfo = DiscID
        logging.debug(f'Done reading disc ID: {self._DiscIDInfo}')

        self._DiscInfo = self._Musicbrainz.getDiscInfo(self._DiscIDInfo)
        logging.debug(f'Disc info: {self._DiscInfo}')

    def getDiscID(self) -> discid.Disc:
        return self._DiscIDInfo

    def getTitle(self) -> str:
        return self._DiscInfo.Title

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
        return DiscIDDir / 'discid.toml'

    def rip(self, Config: config.Config) -> List[disc.AudioTrack]:
        # Write save discid to archive directory.
        DiscIDPath = self.getDiscIDPath(Config)

        DiscIDPath.parent.mkdir(parents=True, exist_ok=True)

        DiscIDDict = discIDToDict(self._DiscIDInfo)

        with open(DiscIDPath, 'wb') as OutFile:
            tomli_w.dump(DiscIDDict, OutFile)

        Ripper = ripper.createAudioRipper(Config)
        return Ripper.rip(self)

    def transcode(self, Config: config.Config) -> List[disc.AudioTrack]:
        from dartt.transcoder import createAudioTranscoder

        Ripper = ripper.createAudioRipper(Config)
        Transcoder = createAudioTranscoder(Config)

        for Track in self.getTrackInfo():
            RippedPath = Ripper.getArchivedPath(Track)
            if not RippedPath.exists():
                continue

            TranscodedPath = Transcoder.getTranscodedPath(Track)
            if not TranscodedPath.exists():
                Result = Transcoder.transcode(RippedPath, Track)
                assert Result.exists()

def isDiscIDEqual(A: discid.Disc, B: discid.Disc):
    if A.id != B.id:
        return False
    if A.freedb_id != B.freedb_id:
        return False
    if A.submission_url != B.submission_url:
        return False
    if A.toc_string != B.toc_string:
        return False
    if A.first_track_num != B.first_track_num:
        return False
    if A.last_track_num != B.last_track_num:
        return False
    if A.sectors != B.sectors:
        return False
    if A.mcn != B.mcn:
        return False
    if len(A.tracks) != len(B.tracks):
        return False
    for NewTrack, BTrack in zip(A.tracks, B.tracks):
        if NewTrack.number != BTrack.number:
            return False
        if NewTrack.offset != BTrack.offset:
            return False
        if NewTrack.sectors != BTrack.sectors:
            return False
        if NewTrack.seconds != BTrack.seconds:
            return False
        if NewTrack.isrc != BTrack.isrc:
            return False
    return True
