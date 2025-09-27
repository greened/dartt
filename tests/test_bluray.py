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

import discid
import getpass
from pathlib import Path
import pyfakefs
import pytest
import sh
from tempfile import  TemporaryDirectory
from typing import Callable, Dict, Iterable, Sequence

from dartt.bluray import (
    BluRay, getBluRayXMLFromDiscInfoDict
)
import dartt.optical as optical

from . import common

def test_bluray_open(
        fs,
        DefaultConfig,
        PatchedPyUdevFactory,
        PatchedUDisksCtlFactory,
        PatchedPassCommand,
):
    Mock = common.MockBDTree()
    PatchedUDisksCtlFactory(Mock, common.MockUDFTree())

    PatchedPyUdevFactory(['sr0'], ['/dev/sr0'], ['BD'])

    assert optical.detectOpticalDrives(DefaultConfig)

    for Device in optical.detectOpticalDrives(DefaultConfig):
        Disc = Device.open()
        assert isinstance(Disc, BluRay)
        assert Disc._XMLDict == Mock._Dict


def test_bluray_open_no_xml(
        fs,
        DefaultConfig,
        PatchedPyUdevFactory,
        PatchedUDisksCtlFactory,
        PatchedPassCommand,
):
    Mock = common.MockBDTree(NoXML=True)
    PatchedUDisksCtlFactory(Mock, common.MockUDFTree())

    PatchedPyUdevFactory(['sr0'], ['/dev/sr0'], ['BD'])

    assert optical.detectOpticalDrives(DefaultConfig)

    for Device in optical.detectOpticalDrives(DefaultConfig):
        Disc = Device.open()
        assert isinstance(Disc, BluRay)
        Mock = common.MockBDTree()
        assert not Disc._XMLDict


@pytest.mark.parametrize(
    'Separator, Tag, ExpectedName, ExpectedSeason',
    [
        ('-', 'Season 1', 'Fake BD', 'Season 1'),
        (';', 'season 1', 'Fake BD', 'season 1'),
        (':', 'Season 1', 'Fake BD', 'Season 1'),
        (':', 'The Beginning', 'Fake BD : The Beginning', None),
        ('%', 'Season 1', 'Fake BD % Season 1', None)
    ]
)
def test_bluray_get_name_and_season(
        fs,
        DefaultConfig,
        DefaultBDDevice,
        Separator,
        Tag,
        ExpectedName,
        ExpectedSeason,
):
    Mock = common.MockBDTree(NoXML=False, SepChar=Separator, Suffix=Tag)
    Disc = BluRay(Mock._Dict)

    Name, Season = Disc.getNameAndSeason()

    assert Name == ExpectedName
    assert Season == ExpectedSeason
    if Season:
        assert Disc.isTV()


@pytest.mark.parametrize(
    'Separator, Tag, ExpectedName, ExpectedSeason',
    [
        ('-', 'Season 1', 'My Show', 'Season 1'),
        (';', 'season 1', 'My Show', 'season 1'),
        (':', 'Season 1', 'My Show', 'Season 1'),
        (':', 'The Beginning', 'My Show : The Beginning', None),
        ('%', 'Season 1', 'My Show % Season 1', None)
    ]
)
def test_bluray_get_name_and_season_no_metadata(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultBDDevice,
        Separator,
        Tag,
        ExpectedName,
        ExpectedSeason,
        InputSequenceFactory,
):
    with monkeypatch.context() as M:
        Input = InputSequenceFactory([f'My Show {Separator} {Tag}'])

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        Disc = BluRay(dict())

        Name, Season = Disc.getNameAndSeason()

        assert Name == ExpectedName
        assert Season == ExpectedSeason
        if Season:
            assert Disc.isTV()

        # Test that we don't have to input again.

        Name2, Season2 = Disc.getNameAndSeason()

        assert Name2 == ExpectedName
        assert Season2 == ExpectedSeason
        if Season2:
            assert Disc.isTV()


@pytest.mark.parametrize('BDType', ['tv', 'movie'])
def test_get_disc_info(
        fs,
        BDType,
        monkeypatch,
        DefaultConfig,
        TVBD,
        MovieBD,
):
    BD = TVBD if BDType == 'tv' else MovieBD

    ExpectedDict = common.getExpectedBDInfoDict(BD)

    Info = BD.getDiscInfo()

    assert Info == ExpectedDict


@pytest.mark.parametrize('BDType', ['tv', 'movie'])
def test_get_disc_info_path(
        fs,
        BDType,
        monkeypatch,
        DefaultConfig,
        TVBD,
        MovieBD,
):
    BD = TVBD if BDType == 'tv' else MovieBD

    ExpectedPath = common.getExpectedBDCollectionInfoPath(DefaultConfig, BD)

    Dir = BD.getDiscInfoPath(DefaultConfig)

    assert Dir == ExpectedPath


@pytest.mark.parametrize('BDType', ['tv', 'movie'])
def test_get_disc_info_with_tracks(
        fs,
        BDType,
        monkeypatch,
        DefaultConfig,
        TVBDWithTracks,
        MovieBDWithTracks,
):
    BD = TVBDWithTracks if BDType == 'tv' else MovieBDWithTracks

    ExpectedDict = common.getExpectedBDInfoDict(BD)

    Info = BD.getDiscInfo()

    assert Info == ExpectedDict


@pytest.mark.parametrize('BDType', ['tv', 'movie'])
def test_get_archiver(
        fs,
        BDType,
        DefaultConfig,
        TVBD,
        MovieBD,
):
    BD = TVBD if BDType == 'tv' else MovieBD

    Archiver = BD.getArchiver(DefaultConfig)
    assert Archiver


@pytest.mark.parametrize('BDType', ['tv', 'movie'])
def test_get_archive_transcoder(
        fs,
        BDType,
        DefaultConfig,
        TVBD,
        MovieBD,
):
    BD = TVBD if BDType == 'tv' else MovieBD

    Transcoder = BD.getArchiveTranscoder(DefaultConfig)
    assert Transcoder


@pytest.mark.parametrize('BDType', ['tv', 'movie'])
def test_get_ripper(
        fs,
        BDType,
        DefaultConfig,
        TVBD,
        MovieBD,
):
    BD = TVBD if BDType == 'tv' else MovieBD

    with TemporaryDirectory() as TempDir:
        Ripper = BD.getRipper(DefaultConfig, Path(TempDir))
        assert Ripper


@pytest.mark.parametrize('BDType', ['tv', 'movie'])
def test_get_transcoder(
        fs,
        BDType,
        ToolConfig,
        TVBD,
        MovieBD,
):
    BD = TVBD if BDType == 'tv' else MovieBD

    LinkConfig = ToolConfig(
        {'video': {'transcoder': '/usr/bin/ln'}}
    )
    Transcoder = BD.getTranscoder(LinkConfig)
    assert Transcoder


@pytest.mark.parametrize('BDType', ['tv', 'movie'])
def test_get_tagger(
        fs,
        BDType,
        DefaultConfig,
        TVBD,
        MovieBD,
):
    BD = TVBD if BDType == 'tv' else MovieBD

    Tagger = BD.getTagger(DefaultConfig)
    assert Tagger


@pytest.mark.parametrize('BDType', ['tv', 'movie'])
def test_getBlueRayXMLFromDiscInfoDict(
        fs,
        BDType,
        monkeypatch,
        DefaultConfig,
        TVBD,
        MovieBD,
):
    BD = TVBD if BDType == 'tv' else MovieBD

    ExpectedXML = common.getExpectedBDInfoXML(BD)
    Info = BD.getDiscInfo()
    XML = getBluRayXMLFromDiscInfoDict(Info)

    assert XML == ExpectedXML
