#!/usr/bin/env python3
#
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

from pathlib import Path
import sh
from typing import Callable, Dict, Iterable, Sequence

import dartt.audiocd as audiocd
import dartt.disc as disc
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.ripper import CDParanoiaRipper
from dartt.transcoder import FlacTranscoder

def mockFlacTranscoder(Args):
    assert Args[1] == '--best'
    InputFile = Path(Args[2])
    assert Args[3] == '-o'
    OutputFile = Path(Args[4])
    print(f'Transcoding {InputFile} -> {OutputFile}')
    InputFile.parent.mkdir(parents=True, exist_ok=True)
    OutputFile.parent.mkdir(parents=True, exist_ok=True)
    InputFile.touch()
    OutputFile.touch()

def test_transcode(
        tmp_path,
        monkeypatch,
        configFactory,
        MBFactory: Callable,
        devicesFactory: Callable,
        DiscIDFactory: Callable,
        commandFactory: Callable,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'pyudev.Context.list_devices',
            lambda s, **kwargs: devicesFactory(
                ('sr0', '/dev/sr0'),
                ('sr0', '/dev/sr0'),
                'CD'
            )
        )
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        Drive = optical.detectOpticalDrives(Config)[0]
        CD = audiocd.AudioCD(Drive, MBrainz)
        CDTracks =  CD.getTrackInfo()
        ArchiveDir = Path(Config.getAudioArchiveDir())
        Ripper = CDParanoiaRipper(Config)
        TranscodeDir = Path(Config.getAudioTranscodeDir())
        AudioTracks = map(lambda CDTrack: disc.AudioTrack(ArchiveDir /
                                                          f'{CDTrack.Disc.Artists[0]}' /
                                                          f'{CDTrack.Disc.Title}',
                                                          CDTrack),
                          CDTracks)
        Transcoder = FlacTranscoder(Config)

        M.setattr(
            'subprocess.run',
            lambda Args: (mockFlacTranscoder(Args)
                          if Args[0] == '/usr/bin/flac' else
                          commandFactory(Args, 'password')))

        Ripper.rip(CD)
        for Track in AudioTracks:
            ExpectedInput = (ArchiveDir / f'{Track.Disc.Artists[0]}' /
                             f'{Track.Disc.Title}' /
                             f'{Track.Number:>02}. {Track.Title}.wav')
            TranscodedPath = Transcoder.transcode(ExpectedInput, Track)
            ExpectedOutput = (TranscodeDir / f'{Track.Disc.Artists[0]}' /
                              f'{Track.Disc.Title}' /
                              f'{Track.Number:>02}. {Track.Title}.flac')
            assert ExpectedInput.exists()
            assert ExpectedOutput.exists()
