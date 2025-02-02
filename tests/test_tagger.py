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
from dartt.tagger import MetaFlacTagger, readTagFile
import dartt.utils as utils

def test_tag(
        tmp_path,
        monkeypatch,
        configFactory,
        MBFactory: Callable,
        devicesFactory: Callable,
        DiscIDFactory: Callable,
        commandFactory: Callable,
        FlacCommandFactory: Callable,
        MetaFlacCommandFactory: Callable,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()
    FlacCommand = FlacCommandFactory()
    MetaFlacCommand = MetaFlacCommandFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)
        CDTracks =  CD.getTrackInfo()
        Ripper = CDParanoiaRipper(Config)
        TranscodeDir = Path(Config.getAudioTranscodeDir())
        AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)
        Transcoder = FlacTranscoder(Config)
        Tagger = MetaFlacTagger(Config)
        Tags = {}

        M.setattr(
            'subprocess.run',
            lambda Args: (FlacCommand.run(Args)
                          if Args[0] == '/usr/bin/flac' else
                          MetaFlacCommand.run(Args, Tags) if Args[0] == '/usr/bin/metaflac' else
                          commandFactory(Args, 'password')))

        for Track in AudioTracks:
            ArchivePath = Ripper.getArchivedPath(Track)
            TranscodedPath = Transcoder.transcode(ArchivePath, Track)
            Tags = {}
            TagPath = Tagger.tag(ArchivePath, TranscodedPath, Track)
            ExpectedInput = TranscodedPath
            ExpectedTagfile = (ArchivePath.parent /
                               f'{utils.sanitizeFilename(Track.Title)}.tags')
            ExpectedTags = {
                'TITLE': f'{Track.Title}',
                'ALBUM': f'{Track.Disc.Title}',
                'TRACKNUMBER': f'{Track.Number}',
                'ARTIST': f'{Track.Artist}',
                'PERFORMER': f'{Track.Artist}',
            }

            assert ExpectedInput.exists()
            assert TagPath == ExpectedTagfile
            assert Tags == ExpectedTags


def test_no_dup_tags(
        tmp_path,
        monkeypatch,
        configFactory,
        MBFactory: Callable,
        devicesFactory: Callable,
        DiscIDFactory: Callable,
        commandFactory: Callable,
        FlacCommandFactory: Callable,
        MetaFlacCommandFactory: Callable,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()
    FlacCommand = FlacCommandFactory()
    MetaFlacCommand = MetaFlacCommandFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)
        CDTracks =  CD.getTrackInfo()
        Ripper = CDParanoiaRipper(Config)
        TranscodeDir = Path(Config.getAudioTranscodeDir())
        AudioTracks = [Track for Track in map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)]
        Transcoder = FlacTranscoder(Config)
        Tagger = MetaFlacTagger(Config)
        Tags = {}

        M.setattr(
            'subprocess.run',
            lambda Args: (FlacCommand.run(Args)
                          if Args[0] == '/usr/bin/flac' else
                          MetaFlacCommand.run(Args, Tags) if Args[0] == '/usr/bin/metaflac' else
                          commandFactory(Args, 'password')))

        TagPaths = []
        AllTags = {}
        for Track in AudioTracks:
            ArchivePath = Ripper.getArchivedPath(Track)
            TranscodedPath = Transcoder.transcode(ArchivePath, Track)
            Tags = {}
            TagPaths.append(Tagger.tag(ArchivePath, TranscodedPath, Track))
            AllTags[Track.Number] = Tags


        # Tag again, verify we didn't add any tags and that we created the tag file.
        NewTagPaths = []
        for Track in AudioTracks:
            ArchivePath = Ripper.getArchivedPath(Track)
            TranscodedPath = Transcoder.getTranscodedPath(Track)
            Tags = {}
            NewTagPaths.append(Tagger.tag(ArchivePath, TranscodedPath, Track))
            assert not Tags

        assert NewTagPaths == TagPaths

        for TagPath in TagPaths:
            assert TagPath.exists()
            Tags = readTagFile(TagPath)
            TrackNumber = int(Tags['TRACKNUMBER'])
            assert Tags == AllTags[TrackNumber]


def test_tag_disc(
        tmp_path,
        monkeypatch,
        configFactory,
        MBFactory: Callable,
        devicesFactory: Callable,
        DiscIDFactory: Callable,
        commandFactory: Callable,
        CDParanoiaCommandFactory: Callable,
        FlacCommandFactory: Callable,
        MetaFlacCommandFactory: Callable,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()
    CDParanoiaCommand = CDParanoiaCommandFactory()
    FlacCommand = FlacCommandFactory()
    MetaFlacCommand = MetaFlacCommandFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)
        CDTracks =  CD.getTrackInfo()
        Ripper = CDParanoiaRipper(Config)
        TranscodeDir = Path(Config.getAudioTranscodeDir())
        AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)
        Transcoder = FlacTranscoder(Config)
        Tagger = MetaFlacTagger(Config)
        Tags = {}

        M.setattr(
            'subprocess.run',
            lambda Args: (FlacCommand.run(Args)
                          if Args[0] == '/usr/bin/flac' else
                          CDParanoiaCommand.run(CDTracks, Args)
                          if Args[0] == '/usr/bin/cdparanoia' else
                          MetaFlacCommand.run(Args, Tags) if Args[0] == '/usr/bin/metaflac' else
                          commandFactory(Args, 'password')))

        RippedTracks = Ripper.rip(CD)
        assert len(RippedTracks) == len(CDTracks)

        for Track in AudioTracks:
            ArchivePath = Ripper.getArchivedPath(Track)
            TranscodedPath = Transcoder.transcode(ArchivePath, Track)
            Tags = {}
            TagPath = Tagger.tag(ArchivePath, TranscodedPath, Track)
            ExpectedInput = TranscodedPath
            ExpectedTagfile = (ArchivePath.parent /
                               f'{utils.sanitizeFilename(Track.Title)}.tags')
            ExpectedTags = {
                'TITLE': f'{Track.Title}',
                'ALBUM': f'{Track.Disc.Title}',
                'TRACKNUMBER': f'{Track.Number}',
                'ARTIST': f'{Track.Artist}',
                'PERFORMER': f'{Track.Artist}',
            }

            assert ExpectedInput.exists()
            assert TagPath == ExpectedTagfile
            assert Tags == ExpectedTags
