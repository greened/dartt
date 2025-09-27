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

import contextlib
import discid
import importlib
from pathlib import Path
from typing import (
    Any, Callable, Concatenate, Dict, Iterable, List, Sequence, Type
)
import pyfakefs
import pytest
import sh

from dartt.audiocd import AudioCD
from dartt.bluray import BluRay
from dartt.config import Config
from dartt.disc import AudioTrack, VideoDisc, VideoTrack
import dartt.musicbrainz as mb
from dartt.optical import OpticalDrive
import dartt.utils as utils

from . import common


## Fixtures to mock user input.


class InputLoopCounter:
    """Provide a certain input for some number of input iterations, then change
    it."""
    def __init__(
            self,
            FirstInput: str,
            SecondInput: str,
            Count: int
    ):
        """Construct an InputLoopCounter

        :param FirstInput: Input to return Count times
        :param SecondInput: Input to return after iterating Count times
        :param Count: The number of times to return FirstInput
        :returns: An InputLoopCounter

        """
        self._Value = 0
        self._Count = Count
        self._FirstInput = FirstInput
        self._SecondInput = SecondInput

    @property
    def value(
            self
    ):
        return self._Value

    def generateInput(
            self
    ) -> str:
        """Return input to be consumed, based on the number of times the input
        loop has iterated.

        :returns: The generated input

        """
        self._Value += 1
        return (
            self._FirstInput if self._Value <= self._Count
            else self._SecondInput
        )

    def validate(
            self
    ):
        """Perform test validating after input loop execution.

        :returns: Nothing

        """
        # We return FirstInput _Count times, then one more for the SecondInput.
        assert self.value == self._Count + 1


@pytest.fixture
def InputLoopCounterFactory() -> Callable[[str, str, str], InputLoopCounter]:
    """ Return a factory to create an InputLoopCounter.

    :returns: An InputLoopCounter factory

    """
    def makeInputLoopCounter(
            FirstInput: str,
            SecondInput: str,
            Count: int
    ) -> InputLoopCounter:
        """ Create an InputLoopCounter.

        :param FirstInput: The input string to return Count times
        :param SecondInput: The input string to return after Count times
        :param Count: The number of times to return FirstInput
        :returns: An InputLoopCounter

        """
        return InputLoopCounter(FirstInput, SecondInput, Count)

    return makeInputLoopCounter


class InputSequence:
    """Provide a set series of input values."""
    def __init__(
            self,
            Input: Sequence[str],
    ):
        """Construct an InputSequence

        :param Input: Sequence of inputs to generate
        :returns: An InputSequence

        """
        self._Input = Input

    def generateInput(
            self
    ) -> str:
        """Return input to be consumed, based on the given sequence.

        :returns: The generated input

        """
        assert len(self._Input) > 0
        Value = self._Input.pop(0) + '\n'
        print(f'Generating input "{Value}"')
        return Value

    def validate(
            self
    ):
        """Perform test validating after input loop execution.

        :returns: Nothing

        """
        assert len(self._Input) == 0


@pytest.fixture
def InputSequenceFactory() -> Callable[[Sequence[str]], InputSequence]:
    """ Return a factory to create an InputSequence.

    :returns: An InputSequence factory

    """
    def makeInputSequence(
            Input: Sequence[str]
    ) -> InputSequence:
        """ Create an InputSequence.

        :param Input: A sequence of input to generate
        :returns: An InputSequence

        """
        return InputSequence(Input)

    return makeInputSequence


## Fixtures to mock various pieces of dartt.


@pytest.fixture
def ConfigFactory(
        fs,
        monkeypatch,
) -> Callable[[dict], Config]:
    """ Return a factory to create a Config.

    :param fs: pyfakefs filesystem.
    :param monkeypatch: A monkeypatcher
    :returns: A Config factory

    """

    def makeConfig(ConfigDict: dict) -> Config:
        """ Create an InputSequence.

        :param ConfigDict: A dict of config values
        :returns: A Config

        """
        with monkeypatch.context() as M:
            # Force the config to not exist.
            M.setattr('pathlib.Path.exists', lambda _: False)

            # Do not prompt for config values.
            M.setattr('builtins.input', lambda _: 'n')

            NewConfig = Config()

        NewConfig._items.update(ConfigDict)
        return NewConfig

    return makeConfig


@pytest.fixture
def DefaultConfig(
        ConfigFactory,
) -> Config:
    """Return a default Config object.

    :param ConfigFactory: A factory fixture to generate the Config.
    :returns: A Config object initialized with defaults appropriate for testing.

    """
    DefaultConfig = {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/password"],
        },
        'base_output_dir': str(Path.home()),
        'audio': {
            'quality': 'Very High',
            'archiver': '/usr/bin/cdparanoia',
            'archive_transcoder': '/usr/bin/flac',
            'ripper': '/usr/bin/cdparanoia',
            'ripper_delay': '0',
            'ripper_args': [],
            'archive_output_dir': str(Path.home() / 'archive/audio'),
            'transcoder': '/usr/bin/flac',
            'transcode_output_dir': str(Path.home() / 'music'),
            'tagger': '/usr/bin/metaflac',
        },
        'video': {
            'quality': 'Very High',
            'archiver': '/usr/bin/makemkvcon',
            'archive_mode': 'directory',
            'archive_transcoder': '/usr/bin/cp',
            'ripper': '/usr/bing/makemkvcon',
            'rip_mode': 'directory',
            'tv': {
                'archive_output_dir': str(Path.home() / 'archive/video/tv'),
                'transcode_output_dir': str(Path.home() / 'video/tv'),
            },
            'movie': {
                'archive_output_dir': str(Path.home() / 'archive/video/movies'),
                'transcode_output_dir': str(Path.home() / 'video/movies'),
            },
            'transcoder': '/usr/bin/ln',
            'tagger': '',
        }
    }

    return ConfigFactory(DefaultConfig)


@pytest.fixture
def ToolConfig(
        ConfigFactory,
) -> Config:
    """Return a factory to generate a config object using provided tools.

    :param ConfigFactory: A factory fixture to generate the Config.
    :returns: A factory to create a config object.

    """
    def makeConfig(ToolDict: dict) -> Config:
        """ Create a config object from some defaults and assigned tools.

        :param ConfigDict: A dict of tools to set in the config.
        :returns: A Config object.

        """
        DefaultConfig = {
            'musicbrainz': {
                'user': 'dartt',
                'password_cmd': ["pass", "musicbrainz.org/password"],
            },
            'base_output_dir': str(Path.home()),
            'audio': {
                'quality': 'Very High',
                'archiver': '/usr/bin/cdparanoia',
                'archive_transcoder': '/usr/bin/flac',
                'ripper': '/usr/bin/cdparanoia',
                'ripper_delay': '0',
                'ripper_args': [],
                'archive_output_dir': str(Path.home() / 'archive/audio'),
                'transcoder': '/usr/bin/flac',
                'transcode_output_dir': str(Path.home() / 'music'),
                'tagger': '/usr/bin/metaflac',
            },
            'video': {
                'quality': 'Very High',
                'archiver': '/usr/bin/dd',
                'archive_mode': 'udf',
                'archive_transcoder': '/usr/bin/cp',
                'ripper': '/usr/bin/dd',
                'rip_mode': 'udf',
                'tv': {
                    'archive_output_dir': str(Path.home() / 'archive/video/tv'),
                    'transcode_output_dir': str(Path.home() / 'videos/tv'),
                },
                'movie': {
                    'archive_output_dir': str(Path.home() / 'archive/video/movies'),
                    'transcode_output_dir': str(Path.home() / 'videos/movies'),
                },
                'transcoder': '/usr/bin/ln',
                'tagger': '',
            }
        }

        def replaceValues(ToolDict, DefaultDict):
            for Key, Value in ToolDict.items():
                if isinstance(Value, dict):
                    replaceValues(Value, DefaultDict[Key])
                    continue
                DefaultDict[Key] = Value

        replaceValues(ToolDict, DefaultConfig)

        return ConfigFactory(DefaultConfig)

    return makeConfig


@pytest.fixture
def MusicBrainzMockFactory() -> Callable[[], common.MockMusicBrainz]:
    """Generate a factory to create MockMusicBrainz objects.

    :returns: A Callable that generates a MockMusicBrainz objects.

    """
    def makeMB() -> common.MockMusicBrainz:
        """Factory to generate a MockMusicBrainz object.

        :returns: A MockMusicBrainz object with some test data.

        """
        return common.MockMusicBrainz()

    return makeMB


@pytest.fixture
def MusicBrainzMock(
        MusicBrainzMockFactory
) -> common.MockMusicBrainz:
    """Generate a MockMusicBrainz object for testing.

    :param MusicBrainzMockFactory: The MusicBrainzMockFactory fixture.
    :returns: A generate MockMusizBrainz object with test data.

    """
    return MusicBrainzMockFactory()


@pytest.fixture
def DiscIDFactory() -> Callable[[], common.MockDiscID]:
    """Return a factory to create MockDiscID objects.

    :returns: A factory that generates MockDiscID objects.

    """
    def makeDiscID(IncludeOptional=True, ID='frobnitz') -> common.MockDiscID:
        """Generate a MockDiscID object.

        :param IncludeOptional: Whether to include optional DiscID data.
        :param ID: A string to use as the DiscID ID.
        :returns: A MockDiscID object with some test daata.

        """
        return common.MockDiscID(IncludeOptional, ID)

    return makeDiscID


@pytest.fixture
def DefaultDiscID(
        DiscIDFactory
) -> common.MockDiscID:
    """Return a default MockDiscID object.

    :returns: A MockDiscID object with test data.

    """
    return DiscIDFactory()


@pytest.fixture
def BDTreeFactory() -> Callable[[], common.MockBDTree]:
    """Return a factory to create MockBDTree objects.

    :returns: A factory that generates MockBDTree objects.

    """
    def makeBDTree(
            NoXML=False, SepChar='-', Suffix='Season 1'
    ) -> common.MockBDTree:
        """Generate a MockBDTree object.

        :param NoXML: Whether to use missing metadata.
        :param SepChar: A character to separate name and season.
        :param Suffix: A string to use for the season.
        :returns: A MockBDTree object with some test daata.

        """
        return common.MockBDTree(NoXML, SepChar, Suffix)

    return makeBDTree


@pytest.fixture
def TVBDTree(
        BDTreeFactory
) -> common.MockBDTree:
    """Return a MockBDTree object for tv episodes.

    :returns: A MockBDTree object with test data.

    """
    return BDTreeFactory()


@pytest.fixture
def MovieBDTree(
        BDTreeFactory
) -> common.MockBDTree:
    """Return a MockBDTree object for movies.

    :returns: A MockBDTree object with test data.

    """
    return BDTreeFactory(SepChar='', Suffix='')


@pytest.fixture
def MakeMKVTreeFactory() -> Callable[[], common.MockMakeMKVTree]:
    """Return a factory to create MockMakeMKVTree objects.

    :returns: A factory that generates MockMakeMKVTree objects.

    """
    def makeMakeMKVTree(
            NoXML=False, SepChar='-', Suffix='Season 1'
    ) -> common.MockMakeMKVTree:
        """Generate a MockMakeMKVTree object.

        :param NoXML: Whether to use missing metadata.
        :param SepChar: A character to separate name and season.
        :param Suffix: A string to use for the season.
        :returns: A MockMakeMKVTree object with some test daata.

        """
        return common.MockMakeMKVTree(NoXML, SepChar, Suffix)

    return makeMakeMKVTree


@pytest.fixture
def TVMakeMKVTree(
        MakeMKVTreeFactory
) -> common.MockMakeMKVTree:
    """Return a tv MockMakeMKVTree object.

    :returns: A MockMakeMKVTree object with test data.

    """
    return MakeMKVTreeFactory()


@pytest.fixture
def MovieMakeMKVTree(
        MakeMKVTreeFactory
) -> common.MockMakeMKVTree:
    """Return a movie MockMakeMKVTree object.

    :returns: A MockMakeMKVTree object with test data.

    """
    return MakeMKVTreeFactory(SepChar='', Suffix='')


@pytest.fixture
def DeviceFactory() -> Callable[[Sequence[str]], common.MockDevice]:
    """Return a factory to create MockDevice objects.

    :returns: A factory that generates MockDevice objects.
    """
    def makeDevice(
            Name: str,
            Node: str,
            DiscType: str
    ) -> common.MockDevice:
        """Generate a MockDevice object.

        :param Name: The name of the device to create.
        :param Node: The device path for the device.
        :param DiscType: The type of device, CD, DVD, etc.
        :returns: A MockDevice object.

        """
        return common.MockDevice(Name, Node, DiscType)

    return makeDevice


@pytest.fixture
def DefaultBDDevice(DeviceFactory) -> common.MockDevice:
    return DeviceFactory('/dev/sr0', '/dev/sr0', 'BD')


@pytest.fixture
def DefaultBDDrive(
        DefaultBDDevice, DefaultConfig, PatchedPassCommand
) -> OpticalDrive:
    return OpticalDrive(DefaultBDDevice, DefaultConfig)


@pytest.fixture
def DefaultCDDevice(DeviceFactory) -> common.MockDevice:
    return DeviceFactory('/dev/sr0', '/dev/sr0', 'CD')


@pytest.fixture
def DefaultCDDrive(
        DefaultCDDevice, DefaultConfig, PatchedPassCommand
) -> OpticalDrive:
    return OpticalDrive(DefaultCDDevice, DefaultConfig)


@pytest.fixture
def DevicesFactory(fs) -> Callable[[Sequence[str]], common.MockDevices]:
    """Generate a MockDevices object

    :returns: A factory to generate MockDevice objects."""
    def makeDevices(
            Names: Sequence[str],
            Nodes: Sequence[str],
            DiscTypes: Sequence[str],
    ) -> common.MockDevices:
        """A factory to generate MockDevice objects.

        :param Names: A list of names for created devices.
        :param Nodes: A list of paths for created devices.
        :param DiscTypes: A list fo disc types for devices (CD, DVD, etc.).
        :returns: A MockDevices object.

        """
        return common.MockDevices(Names, Nodes, DiscTypes)

    return makeDevices


@pytest.fixture
def DefaultDevices(
        DevicesFactory
):
    """Return a default MockDevices object suitable for testing.

    :param: DevicesFactory: The fixture to generate devices.
    :returns: A MockDevices object with default test data.

    """
    return DevicesFactory(['sr0'], ['/dev/sr0'], ['CD'])


@pytest.fixture
def DefaultBDDevices(
        DevicesFactory
):
    """Return a default MockDevices object suitable for testing.

    :param: DevicesFactory: The fixture to generate devices.
    :returns: A MockDevices object with default test data.

    """
    return DevicesFactory(
        ['sr0', 'loop1'], ['/dev/sr0', '/dev/loop1'], ['BD', 'LOOP']
    )


@pytest.fixture
def CommandFactory(fs) -> Callable[[str, str], Type]:
    """Return a factory that create MockCommand objects.

    :returns: A factory to generate MockCommand objects.
    """
    def makeCommand(Command: str, Output: str) -> Type:
        """A factory to create MockCommand objects.

        :param Command: The path of the create MockCommand.
        :param Output: Output for the MockCommand to generate.
        :returns: A MockCommand objects.

        """
        return common.MockCommand(Command, Output)

    return makeCommand


@pytest.fixture
def EchoSubprocessFactory(fs) -> Callable[
    [],
    common.MockEchoSubprocess
]:
    """Return a factory to generate MockEchoSubprocesss.

    :returns: A Factory to generate MockEchoSubprocesss.

    """
    def makeSubprocess() -> common.MockEchoSubprocess:
        """Generate MockEchoSubprocesss.

        :returns: A MockEchoSubprocess to echo input.

        """
        return common.MockEchoSubprocess()

    return makeSubprocess


@pytest.fixture
def BlockdevSubprocessFactory(fs) -> Callable[
    [],
    common.MockBlockdevSubprocess
]:
    """Return a factory to generate MockBlockdevSubprocesss.

    :returns: A Factory to generate MockBlockdevSubprocesss.

    """
    def makeSubprocess() -> common.MockBlockdevSubprocess:
        """Generate MockBlockdevSubprocesss.

        :returns: A MockBlockdevSubprocess to echo input.

        """
        return common.MockBlockdevSubprocess()

    return makeSubprocess


@pytest.fixture
def CDParanoiaSubprocessFactory(fs) -> Callable[
    [common.MockCDParanoiaSubprocessConstructorArg],
    common.MockCDParanoiaSubprocess
]:
    """Return a factory to generate MockCDParanoiaSubprocesss.

    :returns: A Factory to generate MockCDParanoiaSubprocesss.

    """
    def makeSubprocess(
            CDTracks: common.MockCDParanoiaSubprocessConstructorArg
    ) -> common.MockCDParanoiaSubprocess:
        """Generate MockCDParanoiaSubprocesss.

        :param CDTracks: A sequence of MockDiscIDTracks to generate mock output.
        :returns: A MockCDParanoiaSubprocess to generate files based on CDTracks.

        """
        return common.MockCDParanoiaSubprocess(CDTracks)

    return makeSubprocess


@pytest.fixture
def DefaultCDParanoiaSubprocess(
        CDParanoiaSubprocessFactory,
        DefaultDiscID
) -> common.MockCDParanoiaSubprocess:
    """Return a default MockCDParanoiaSubprocess.

    :param CDParanoiaSubprocessFactory: Factory for MockCDParanoiaSubprocesss.
    :param DefaultDiscID: A MockDiscID with some default data.
    :returns: A MockCDParanoiaSubprocess that generates default data.
    """
    return CDParanoiaSubprocessFactory(DefaultDiscID.tracks)


@pytest.fixture
def DDSubprocessFactory(fs) -> Callable[
    [common.MockDDSubprocessConstructorArg],
    common.MockDDSubprocess
]:
    """Return a factory to generate MockDDSubprocesss.

    :returns: A Factory to generate MockDDSubprocesss.

    """
    def makeSubprocess(
            BD: common.MockDDSubprocessConstructorArg
    ) -> common.MockDDSubprocess:
        """Generate MockDDSubprocesss.

        :param BD: A MockBDTree
        :returns: A MockDDSubprocess to generate files based on BD.

        """
        return common.MockDDSubprocess(BD)

    return makeSubprocess


@pytest.fixture
def TVDDSubprocess(
        DDSubprocessFactory,
        TVBDTree,
) -> common.MockDDSubprocess:
    """Return a MockDDSubprocess for tv discs.

    :param DDSubprocessFactory: Factory for MockDDSubprocesss.
    :returns: A MockDDSubprocess that generates tv disc data.
    """
    return DDSubprocessFactory(TVBDTree)


@pytest.fixture
def MovieDDSubprocess(
        DDSubprocessFactory,
        MovieBDTree,
) -> common.MockDDSubprocess:
    """Return a MockDDSubprocess for movie discs.

    :param DDSubprocessFactory: Factory for MockDDSubprocesss.
    :returns: A MockDDSubprocess that generates movie disc data.
    """
    return DDSubprocessFactory(MovieBDTree)


@pytest.fixture
def MakeMKVConSubprocessFactory(fs) -> Callable[
    [common.MockMakeMKVConSubprocessConstructorArg],
    common.MockMakeMKVConSubprocess
]:
    """Return a factory to generate MockMakeMKVConSubprocesss.

    :returns: A Factory to generate MockMakeMKVConSubprocesss.

    """
    def makeSubprocess(
            BDTreeAndTracks: common.MockMakeMKVConSubprocessConstructorArg
    ) -> common.MockMakeMKVConSubprocess:
        """Generate MockMakeMKVConSubprocesss.

        :param BDTreeAndTracks: A tuple[MockBDTree, list[VideoTrack]].
        :returns: A MockMakeMKVConSubprocess to generate files based on BD.

        """
        return common.MockMakeMKVConSubprocess(BDTreeAndTracks)

    return makeSubprocess


@pytest.fixture
def TVMakeMKVConSubprocess(
        MakeMKVConSubprocessFactory,
        TVBDTree,
        TVTracks,
) -> common.MockMakeMKVConSubprocess:
    """Return a MockMakeMKVConSubprocess to simulate TV disc processing.

    :param MakeMKVConSubprocessFactory: Factory for MockMakeMKVConSubprocesss.
    :returns: A MockMakeMKVConSubprocess that generates default data.
    """
    return MakeMKVConSubprocessFactory((TVBDTree, TVTracks))


@pytest.fixture
def MovieMakeMKVConSubprocess(
        MakeMKVConSubprocessFactory,
        MovieBDTree,
        MovieTracks,
) -> common.MockMakeMKVConSubprocess:
    """Return a MockMakeMKVConSubprocess to simulate movie disc processing..

    :param MakeMKVConSubprocessFactory: Factory for MockMakeMKVConSubprocesss.
    :returns: A MockMakeMKVConSubprocess that generates default data.
    """
    return MakeMKVConSubprocessFactory((MovieBDTree, MovieTracks))


@pytest.fixture
def XorrisofsSubprocessFactory(fs) -> Callable[
    [common.MockXorrisofsSubprocessConstructorArg],
    common.MockXorrisofsSubprocess
]:
    """Return a factory to generate MockXorrisofsSubprocesss.

    :returns: A Factory to generate MockXorrisofsSubprocesss.

    """
    def makeSubprocess(
            BD: common.MockXorrisofsSubprocessConstructorArg
    ) -> common.MockXorrisofsSubprocess:
        """Generate MockXorrisofsSubprocesss.

        :param BD: A MockBDTree
        :returns: A MockXorrisofsSubprocess to generate files based on BD.

        """
        return common.MockXorrisofsSubprocess(BD)

    return makeSubprocess


@pytest.fixture
def TVBDXorrisofsSubprocess(
        XorrisofsSubprocessFactory,
        TVBDTree,
) -> common.MockXorrisofsSubprocess:
    """Return a MockXorrisofsSubprocess for tv discs.

    :param XorrisofsSubprocessFactory: Factory for MockXorrisofsSubprocesss.
    :returns: A MockXorrisofsSubprocess that generates tv data.
    """
    return XorrisofsSubprocessFactory(TVBDTree)


@pytest.fixture
def MovieBDXorrisofsSubprocess(
        XorrisofsSubprocessFactory,
        MovieBDTree,
) -> common.MockXorrisofsSubprocess:
    """Return a MockXorrisofsSubprocess for movie discs.

    :param XorrisofsSubprocessFactory: Factory for MockXorrisofsSubprocesss.
    :returns: A MockXorrisofsSubprocess that generates movie data.
    """
    return XorrisofsSubprocessFactory(MovieBDTree)


@pytest.fixture
def MkudffsSubprocessFactory(fs) -> Callable[
    [],
    common.MockMkudffsSubprocess
]:
    """Return a factory to generate MockMkudffsSubprocesss.

    :returns: A Factory to generate MockMkudffsSubprocesss.

    """
    def makeSubprocess() -> common.MockMkudffsSubprocess:
        """Generate MockMkudffsSubprocesss.

        :param BD: A MockBDTree
        :returns: A MockMkudffsSubprocess to generate files based on BD.

        """
        return common.MockMkudffsSubprocess()

    return makeSubprocess


@pytest.fixture
def TVMkudffsSubprocess(
        MkudffsSubprocessFactory,
) -> common.MockMkudffsSubprocess:
    """Return a MockMkudffsSubprocess for tv discs.

    :param MkudffsSubprocessFactory: Factory for MockMkudffsSubprocesss.
    :returns: A MockMkudffsSubprocess that generates tv data.
    """
    return MkudffsSubprocessFactory()


@pytest.fixture
def MovieMkudffsSubprocess(
        MkudffsSubprocessFactory,
) -> common.MockMkudffsSubprocess:
    """Return a MockMkudffsSubprocess for movie discs.

    :param MkudffsSubprocessFactory: Factory for MockMkudffsSubprocesss.
    :returns: A MockMkudffsSubprocess that generates movie data.
    """
    return MkudffsSubprocessFactory()


@pytest.fixture
def FlacSubprocessFactory(fs) -> Callable[[], common.MockDiscID]:
    """Return a factory to generate MockFlacSubprocesss.

    :returns: A Factory to generate MockFlacSubprocesss.

    """
    def makeSubprocess() -> common.MockFlacSubprocess:
        """Generate a MockFlacSubprocess.

        :returns: A MockFlacSubprocess.

        """
        return common.MockFlacSubprocess()

    return makeSubprocess


@pytest.fixture
def DefaultFlacSubprocess(
    FlacSubprocessFactory
) -> common.MockFlacSubprocess:
    """Generate a default MockFlacSubprocess.

    :param FlacSubprocessFactory: Factory for MockFlacSubprocesss.
    :returns: A MockFlacSubprocess that generates default data.

    """
    return FlacSubprocessFactory()


@pytest.fixture
def MusicBrainzFactory(
        PatchedPassCommand
) -> Callable[[Config], mb.MusicBrainz]:
    """Return a factory that generates MusicBrainz objects.

    :returns: A factory to create MusicBrainz objects.

    """
    def makeMusicBrainz(
            Config: Config,
    ) -> mb.MusicBrainz:
        """Generate a MusicBrainz object.

        :param Config: A config to use in the generated object.
        :returns: A MusicBrainz object.

        """
        return mb.MusicBrainz(
            Config,
        )

    return makeMusicBrainz


@pytest.fixture
def DefaultMusicBrainz(
        MusicBrainzFactory,
        DefaultConfig,
) -> mb.MusicBrainz:
    """Generate a default MusicBrainz object.

    :param MusicBrainzFactory: A fixture to generate MusicBrainz objects.
    :param DefaultConfig: A default Config fixture.
    :returns: A MusicBrainz object with a default config.

    """
    return MusicBrainzFactory(DefaultConfig)


@pytest.fixture
def PatchedMusicBrainzFactory(
        MusicBrainzMock,
        monkeypatch,
) -> Callable[[Dict[str, Dict[str, Any]]], None]:
    """Return a factory to patch musicbrainzngs routines.

    :param MusicBrainzMock: A fixture used to patch behavior.
    :param monkeypatch: The patcher.
    :returns: A factory that patches musicbrainzngs to return test data.

    """
    def makePatchedMusicBrainz(Info: Dict[str, Dict[str, Any]]) ->  None:
        monkeypatch.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: Info
        )

    return makePatchedMusicBrainz


@pytest.fixture
def PatchedDefaultMusicBrainz(
        PatchedMusicBrainzFactory,
):
    """Patch a default musicbrainzngs.

    :param PatchedMusicBrainzFactory: A factory to do the patching.

    """
    PatchedMusicBrainzFactory(common.MockMusicBrainz().info)


@pytest.fixture
def CDFactory() -> Callable[[common.MockDiscID, mb.MusicBrainz], AudioCD]:
    """Return a factory to generate AudioCD objects.

    :returns: A factory to create AudioCD objects.
    """
    def makeCD(
            DiscID: common.MockDiscID,
            MB: mb.MusicBrainz,
    ) -> AudioCD:
        """Generate an AudioCD object.

        :param DiscID: A MockDiscID containing test data.
        :param MB: A MusicBrainz object.
        :returns: An AudioCD object with test data.

        """
        return AudioCD(
            DiscID,
            MB
        )

    return makeCD


@pytest.fixture
def DefaultCD(
        CDFactory,
        DefaultDiscID,
        DefaultMusicBrainz,
        PatchedDefaultMusicBrainz,
) -> AudioCD:
    """Generate a default AudioCD object.

    :param CDFactory: A factory to create AudioCD objects.
    :param DefaultDiscID: Default disc data to use.
    :param DefaultMusicBrainz: Default musicbrainz data to use.
    :param PatchedDefaultMusicBrainz: Fixture patching musicbrainzngs.

    :returns: An AudioCD object containing default test data.

    """
    return CDFactory(DefaultDiscID, DefaultMusicBrainz)


@pytest.fixture
def BDFactory(
        DefaultBDDevice, DefaultConfig
) -> Callable[[common.MockBDTree], BluRay]:
    """Return a factory to generate BluRay objects.

    :param DefaultBDDevice: A MockDevice for BD.
    :param DefaultConfig: Config to use.
    :returns: A factory to create BluRay objects.
    """
    def makeBD(
            MockTree: common.MockBDTree,
    ) -> BluRay:
        """Generate a BluRay object.

        :param MockTree: A MockBDTree containing test data.
        :returns: A BluRay object with test data.

        """
        return BluRay(MockTree._Dict)

    return makeBD


@pytest.fixture
def VideoTracksFactory() -> Callable[
        [Config, VideoDisc, list[dict]], list[VideoTrack]
]:
    """Return a factory to create MockBDTree objects.

    :returns: A factory that generates MockBDTree objects.

    """
    def makeTracks(
            Config: Config,
            Disc: VideoDisc,
            TrackInfo: list[dict],
    ) -> list[VideoTrack]:
        """Generate a list of video tracks.

        :param Config: A config object
        :param Disc: The Disc that will contain the tracks.
        :param TrackInfo: A list of maps containing track information.
        :returns: A list of video tracks with some test daata.

        """
        Tracks = list()
        for Info in TrackInfo:
            Track = VideoTrack(
                Config,
                Disc,
                int(Info['number']),
                Info['source'],
                Path(Info['ripped'])
            )
            Tracks.append(Track)
        return Tracks

    return makeTracks


@pytest.fixture
def TVBD(
        BDFactory,
        TVBDTree,
) -> BluRay:
    """Generate a default BluRay object for tv episodes.

    :param BDFactory: A factory to create BluRay objects.
    :param TVBDTree: Disc data to use.

    :returns: A BluRay object containing default test data.

    """
    return BDFactory(TVBDTree)


@pytest.fixture
def MovieBD(
        BDFactory,
        MovieBDTree,
) -> BluRay:
    """Generate a default BluRay object for movies.

    :param BDFactory: A factory to create BluRay objects.
    :param TVBDTree: Disc data to use.

    :returns: A BluRay object containing default test data.

    """
    return BDFactory(MovieBDTree)


@pytest.fixture
def TVTracks(
        DefaultConfig,
        VideoTracksFactory,
        TVBD,
) -> list[VideoTrack]:
    """Return a default list of tracks.

    :returns: A list of tracks with test data.

    """
    Name, Season = TVBD.getNameAndSeason()
    assert Season
    TrackInfo = [
        {
            'number': 0,
            'source': '00007.mpls',
            'ripped': (
                Path(DefaultConfig.getTVTranscodeDir()) /
                Name /
                Season /
                'FakeBD - Season 1_t00.mkv'
            ),
        },
        {
            'number': 1,
            'source': '00003.mpls',
            'ripped': (
                Path(DefaultConfig.getTVTranscodeDir()) /
                Name /
                Season /
                'FakeBD - Season 1_t01.mkv'
            ),
        },
        {
            'number': 2,
            'source': '00002.mpls',
            'ripped': (
                Path(DefaultConfig.getTVTranscodeDir()) /
                Name /
                Season /
                'FakeBD - Season 1_t02.mkv'
            ),
        },
        {
            'number': 3,
            'source': '00001.mpls',
            'ripped': (
                Path(DefaultConfig.getTVTranscodeDir()) /
                Name /
                Season /
                'FakeBD - Season 1_t03.mkv'
            ),
        },
        {
            'number': 4,
            'source': '00008.mpls',
            'ripped': (
                Path(DefaultConfig.getTVTranscodeDir()) /
                Name /
                Season /
                'FakeBD - Season 1_t04.mkv'
            ),
        },
        {
            'number': 5,
            'source': '00004.mpls',
            'ripped': (
                Path(DefaultConfig.getTVTranscodeDir()) /
                Name /
                Season /
                'FakeBD - Season 1_t05.mkv'
            ),
        },
    ]
    return VideoTracksFactory(DefaultConfig, TVBD, TrackInfo)


@pytest.fixture
def MovieTracks(
        DefaultConfig,
        VideoTracksFactory,
        MovieBD,
) -> list[VideoTrack]:
    """Return a default list of tracks.

    :returns: A list of tracks with test data.

    """
    Name, Season = MovieBD.getNameAndSeason()
    assert not Season
    TrackInfo = [
        {
            'number': 0,
            'source': '00007.mpls',
            'ripped': (
                Path(DefaultConfig.getMovieTranscodeDir()) /
                Name /
                'FakeBD_t00.mkv'
            ),
        },
        {
            'number': 1,
            'source': '00003.mpls',
            'ripped': (
                Path(DefaultConfig.getMovieTranscodeDir()) /
                Name /
                'FakeBD_t01.mkv'
            ),
        },
        {
            'number': 2,
            'source': '00002.mpls',
            'ripped': (
                Path(DefaultConfig.getMovieTranscodeDir()) /
                Name /
                'FakeBD_t02.mkv'
            ),
        },
        {
            'number': 3,
            'source': '00001.mpls',
            'ripped': (
                Path(DefaultConfig.getMovieTranscodeDir()) /
                Name /
                'FakeBD_t03.mkv'
            ),
        },
        {
            'number': 4,
            'source': '00008.mpls',
            'ripped': (
                Path(DefaultConfig.getMovieTranscodeDir()) /
                Name /
                'FakeBD_t04.mkv'
            ),
        },
        {
            'number': 5,
            'source': '00004.mpls',
            'ripped': (
                Path(DefaultConfig.getMovieTranscodeDir()) /
                Name /
                'FakeBD_t05.mkv'
            ),
        },
    ]
    return VideoTracksFactory(DefaultConfig, MovieBD, TrackInfo)


@pytest.fixture
def TVBDWithTracks(
        DefaultConfig,
        TVBD,
        TVTracks,
) -> BluRay:
    """Generate a default BluRay object with tracks.

    :param DefaultConfig: Config to use.
    :param TVBD: Disc to return.
    :param TVTracks: Track info.

    :returns: A BluRay object containing default test data.

    """
    TVBD.addTracks(TVTracks)
    return TVBD


@pytest.fixture
def MovieBDWithTracks(
        DefaultConfig,
        MovieBD,
        MovieTracks,
) -> BluRay:
    """Generate a default BluRay object with tracks.

    :param DefaultConfig: Config to use.
    :param MovieBD: Disc to return.
    :param MovieTracks: Track info.

    :returns: A BluRay object containing default test data.

    """
    MovieBD.addTracks(MovieTracks)
    return MovieBD


@pytest.fixture
def TagsFactory() -> Callable[[AudioCD], Sequence[Dict[str, str]]]:
    """Return a factory to generate test tag data for an AudioCD.

    :returns: A factory to create a tag dictionary.

    """
    def makeTags(CD: AudioCD) -> Sequence[Dict[str, str]]:
        """Generate a dictionary of tags for an AudioCD.

        :param CD: An AudioCD object.
        :returns: A tag dictionary for the given AudioCD.

        """
        return [
            {
                'TITLE': f'{Track.Title}',
                'ALBUM': f'{Track.Disc.Title}',
                'TRACKNUMBER': f'{Track.Number}',
                'ARTIST': f'{Track.Artist}',
                'PERFORMER': f'{Track.Artist}',
            }
            for Track in CD.getTrackInfo()
        ]
    return makeTags


@pytest.fixture
def DefaultTags(
        TagsFactory,
        DefaultCD
) -> Sequence[Dict[str, str]]:
    """Generate default tag data.

    :param TagsFactory: A factory to create tags dictionaries.
    :param DefaultCD: A default CD generator.

    :returns: A dictionary containing default test data.

    """
    return TagsFactory(DefaultCD)


@pytest.fixture
def CueTagsFactory() -> Callable[[AudioCD, Path], List[Dict[str, str]]]:
    """Generate tag data.

    :returns: A factory to create a tag dictionary.

    """
    def makeTags(CD: AudioCD, ArchivedPath: Path) -> List[Dict[str, str]]:
        """Generate a dictionary of tags for an AudioCD.

        :param CD: An AudioCD object.
        :param ArchivedPath: A path for the file being tagged.
        :returns: A tag dictionary for the given AudioCD and Path.

        """
        return {
                'CUESHEET': common.getExpectedCue(CD, ArchivedPath).strip(),
        }
    return makeTags


@pytest.fixture
def DefaultCueTags(
        DefaultCD, CueTagsFactory
) -> Callable[[Path], List[Dict[str, str]]]:
    """Generate default tag data.

    :param DefaultCD: A default CD generator.
    :param CueTagsFactor: A factory to create a tag dictionary.
    :returns: A dictionary containing default test data.

    """
    def makeTags(ArchivedPath: Path) -> List[Dict[str, str]]:
        """Generate a dictionary of tags for a default CD.

        :param ArchivedPath: A path for the file being tagged.
        :returns: A tag dictionary for the given default CD and Path.

        """
        Tags = CueTagsFactory(DefaultCD, ArchivedPath)
        print(f'Returning Tags {Tags}')
        return [Tags]

    return makeTags


@pytest.fixture
def MetaFlacSubprocessFactory(fs) -> Callable[
    [common.MockMetaFlacSubprocessConstructorArg],
    common.MockMetaFlacSubprocess
]:
    """Return a factory to generate MockMetaFlacSubprocesss.

    :returns: A factory to generate MockMetaFlacSubprocesss.

    """
    def makeSubprocess(
            Tags: common.MockMetaFlacSubprocessConstructorArg,
    ) -> common.MockMetaFlacSubprocess:
        """Generate a MockMetaFlacSubprocess.

        :param Tags: A sequence of tags dictionaries.
        :returns: A MockMetaFlacSubprocess that uses the given tag data.

        """
        return common.MockMetaFlacSubprocess(Tags)

    return makeSubprocess


@pytest.fixture
def DefaultMetaFlacSubprocess(
        MetaFlacSubprocessFactory,
        DefaultTags
) -> common.MockMetaFlacSubprocess:
    """Generate a default MockMetaFlacSubprocess.

    :param MetaFlacSubprocessFactory: A Factory for MockMetaFlacSubprocesss.
    :param DefaultTags: Default tag data.

    :returns: A MockMetaFlac command that uses default tag data.

    """
    return MetaFlacSubprocessFactory(DefaultTags)


@pytest.fixture
def ArchiveSubprocessMapFactory(
        CDParanoiaSubprocessMapFactory,
        FlacSubprocessMapFactory,
        MetaFlacSubprocessMapFactory,
) -> Callable[
    [
        common.MockCDParanoiaSubprocessConstructorArg,
        common.MockFlacSubprocessConstructorArg,
        common.MockMetaFlacSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to create a command map for archive tests.

    :param CDParamoiaSubprocessMapFactory: Factory for cdparanoia subprocess map
    :param FlacSubprocessMapFactory: Factory for flac subprocess map
    :param MetaFlacSubprocessMapFactory: Factory for metaflac subprocess map
    :returns: A command dictionary.

    """
    def makeSubprocessMapFactory(
            CDParanoiaFactoryArg: common.MockCDParanoiaSubprocessConstructorArg,
            FlacFactoryArg: common.MockFlacSubprocessConstructorArg,
            MetaFlacFactoryArg: common.MockMetaFlacSubprocessConstructorArg,
    ):
        """Generate a command map for transcoder tests.

        :param CDParanoiaFactoryArg: Constructor argument for cdparanoia.
        :param FlacFactoryArg: Constructor argument for flac
        :param MetaFlacFactoryArg: Constructor argument for metaflac
        :returns: A comamnd map for transcoder tests.

        """
        Result = dict()
        for Factory, FactoryArg in zip(
                [
                    CDParanoiaSubprocessMapFactory,
                    FlacSubprocessMapFactory,
                    MetaFlacSubprocessMapFactory,
                ],
                [CDParanoiaFactoryArg, FlacFactoryArg, MetaFlacFactoryArg],
        ):
            Map = Factory(FactoryArg)
            Result.update(Map)
        # Prevent password prompts when accessing the drive.
        Result['pass'] = common.MockPassSubprocess()
        return Result

    return makeSubprocessMapFactory


@pytest.fixture
def PatchedArchiveSubprocessFactory(
        PatchedSubprocessFactory,
        ArchiveSubprocessMapFactory,
) -> Callable[
    [
        common.MockCDParanoiaSubprocessConstructorArg,
        common.MockFlacSubprocessConstructorArg,
        common.MockMetaFlacSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to patch subprocess.run for archiver tests.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run.
    :param ArchiveSubprocessMapFactory: Factory to create command map.

    :returns: A factory to patch subprocess.run for archiver tests.

    """
    def makeCombinedSubprocess(
            CDParanoiaFactoryArg: common.MockCDParanoiaSubprocessConstructorArg,
            FlacFactoryArg: common.MockFlacSubprocessConstructorArg,
            MetaFlacFactoryArg: common.MockFlacSubprocessConstructorArg,
    ) -> Dict[str, common.MockSubprocess]:
        """Patch subprocess.run for archiver tests.

        :param CDParanoiaFactoryArg: Constructor args for cdparanoia.
        :param FlacFactoryArg: Constructor args for flac.
        :param MetaFlacFactoryArg: Constructor args for metaflac.
        :returns: The command map.

        """
        Map = ArchiveSubprocessMapFactory(
            CDParanoiaFactoryArg, FlacFactoryArg, MetaFlacFactoryArg,
        )
        PatchedSubprocessFactory(Map)
        return Map

    return makeCombinedSubprocess


@pytest.fixture
def PatchedDefaultArchiveSubprocess(
        PatchedArchiveSubprocessFactory,
        DefaultDiscID,
        DefaultCD,
        DefaultConfig,
) -> Dict[str, common.MockSubprocess]:
    """Patch subprocess.run for archiver tests using defaults.

    :param PatchedArchiverSubprocessFactory: Patcher.
    :param DefaultDiscID: Default track info for archiver tests.
    :param DefaultCD: Default AudioCD object for archiver tests.
    :param DefaultConfig: Default Config for archiver tests.
    :returns: The command map.

    """
    return PatchedArchiveSubprocessFactory(
        CDParanoiaFactoryArg=DefaultDiscID.tracks,
        FlacFactoryArg=[],
        MetaFlacFactoryArg=[
            {
                'CUESHEET': common.getExpectedCue(
                    DefaultCD,
                    (
                        Path(DefaultConfig['audio']['archive_output_dir']) /
                        utils.sanitizeFilename(DefaultCD.getArtists()[0]) /
                        utils.sanitizeFilename(DefaultCD.getTitle())
                    ),
                ),
            },
        ],
    )


@pytest.fixture
def BDDDArchiveSubprocessMapFactory(
        DDSubprocessMapFactory,
        BlockdevSubprocessMapFactory,
        XorrisofsSubprocessMapFactory,
        MkudffsSubprocessMapFactory,
) -> Callable[
    [
        common.MockDDSubprocessConstructorArg,
        common.MockXorrisofsSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to create a command map for archive tests.

    :param DDSubprocessMapFactory: Factory for dd subprocess map
    :param BlockdevSubprocessMapfactory: Factory for blockdev MockCommand.
    :param XorrisofsSubprocessMapfactory: Factory for xorrisofs MockCommand.
    :param MkudffsSubprocessMapfactory: Factory for mkudffs MockCommand.
    :returns: A command dictionary.

    """
    def makeSubprocessMapFactory(
            DDFactoryArg: common.MockDDSubprocessConstructorArg,
            XorrisofsFactoryArg: common.MockXorrisofsSubprocessConstructorArg,
    ):
        """Generate a command map for transcoder tests.

        :param DDFactoryArg: Constructor argument for dd.
        :param XorrisosfFactoryArg: Constructor argument for xorrisofs.
        :returns: A comamnd map for archiver tests.

        """
        Result = dict()
        for Factory, FactoryArg in zip(
                [
                    DDSubprocessMapFactory,
                    BlockdevSubprocessMapFactory,
                    XorrisofsSubprocessMapFactory,
                    MkudffsSubprocessMapFactory,
                ],
                [
                    DDFactoryArg,
                    None,
                    XorrisofsFactoryArg,
                    None,
                ],
        ):
            Map = Factory(FactoryArg) if FactoryArg else Factory()
            Result.update(Map)
        return Result

    return makeSubprocessMapFactory


@pytest.fixture
def PatchedBDDDArchiveSubprocessFactory(
        PatchedSubprocessFactory,
        BDDDArchiveSubprocessMapFactory,
) -> Callable[
    [
        common.MockDDSubprocessConstructorArg,
        common.MockXorrisofsSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to patch subprocess.run for archiver tests.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run.
    :param BDDDArchiveSubprocessMapFactory: Factory to create command map.

    :returns: A factory to patch subprocess.run for archiver tests.

    """
    def makeCombinedSubprocess(
            DDFactoryArg: common.MockDDSubprocessConstructorArg,
            XorrisofsFactoryArg: common.MockXorrisofsSubprocessConstructorArg,
    ) -> Dict[str, common.MockSubprocess]:
        """Patch subprocess.run for archiver tests.

        :param DDFactoryArg: Constructor args for dd.
        :param XorrisofsFactoryArg: Constructor args for xorrisofs.
        :returns: The command map.

        """
        Map = BDDDArchiveSubprocessMapFactory(DDFactoryArg, XorrisofsFactoryArg)
        PatchedSubprocessFactory(Map)
        return Map

    return makeCombinedSubprocess


@pytest.fixture
def PatchedTVBDDDArchiveSubprocess(
        PatchedBDDDArchiveSubprocessFactory,
        TVBDTree,
        DefaultConfig,
) -> Dict[str, common.MockSubprocess]:
    """Patch subprocess.run for archiver tests using TV discs.

    :param PatchedArchiverSubprocessFactory: Patcher.
    :param TVBDTree: Test data
    :param DefaultConfig: Default Config for archiver tests.
    :returns: The command map.

    """
    return PatchedBDDDArchiveSubprocessFactory(
        DDFactoryArg=TVBDTree, XorrisofsFactoryArg=TVBDTree
    )


@pytest.fixture
def PatchedMovieBDDDArchiveSubprocess(
        PatchedBDDDArchiveSubprocessFactory,
        MovieBDTree,
        DefaultConfig,
) -> Dict[str, common.MockSubprocess]:
    """Patch subprocess.run for archiver tests using movie discs.

    :param PatchedArchiverSubprocessFactory: Patcher.
    :param MovieBDTree: Test data
    :param DefaultConfig: Default Config for archiver tests.
    :returns: The command map.

    """
    return PatchedBDDDArchiveSubprocessFactory(
        DDFactoryArg=MovieBDTree, XorrisofsFactoryArg=MovieBDTree
    )


@pytest.fixture
def BDMakeMKVConArchiveSubprocessMapFactory(
        MakeMKVConSubprocessMapFactory,
        XorrisofsSubprocessMapFactory,
        MkudffsSubprocessMapFactory,
) -> Callable[
    [
        common.MockMakeMKVConSubprocessConstructorArg,
        common.MockXorrisofsSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to create a command map for archive tests.

    :param MakeMKVConSubprocessMapFactory: Factory for makemkvcon subprocess map
    :param XorrisofsSubprocessMapFactory: Factory for xorrisofs subprocess map
    :param MkudffsSubprocessMapFactory: Factory for mkudffs subprocess map
    :returns: A command dictionary.

    """
    def makeSubprocessMapFactory(
            MakeMKVConFactoryArg: common.MockMakeMKVConSubprocessConstructorArg,
            XorrisofsFactoryArg: common.MockXorrisofsSubprocessConstructorArg,
    ):
        """Generate a command map for transcoder tests.

        :param MakeMKVConFactoryArg: Constructor argument for makemkvcon.
        :param XorrisofsFactoryArg: Constructor argument for xorrisofs.
        :returns: A comamnd map for archiver tests.

        """

        Result = dict()
        for Factory, FactoryArg in zip(
                [
                    MakeMKVConSubprocessMapFactory,
                    XorrisofsSubprocessMapFactory,
                    MkudffsSubprocessMapFactory,
                ],
                [
                    MakeMKVConFactoryArg,
                    XorrisofsFactoryArg,
                    None,
                ],
        ):
            Map = Factory(FactoryArg) if FactoryArg else Factory()
            Result.update(Map)
        return Result

    return makeSubprocessMapFactory


@pytest.fixture
def PatchedBDMakeMKVConArchiveSubprocessFactory(
        PatchedSubprocessFactory,
        BDMakeMKVConArchiveSubprocessMapFactory,
) -> Callable[
    [
        common.MockMakeMKVConSubprocessConstructorArg,
        common.MockXorrisofsSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to patch subprocess.run for archiver tests.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run.
    :param BDMakeMKVConArchiveSubprocessMapFactory: Factory to create command
           map.

    :returns: A factory to patch subprocess.run for archiver tests.

    """
    def makeCombinedSubprocess(
            MakeMKVConFactoryArg: common.MockMakeMKVConSubprocessConstructorArg,
            XorrisofsFactoryArg: common.MockXorrisofsSubprocessConstructorArg,
    ) -> Dict[str, common.MockSubprocess]:
        """Patch subprocess.run for archiver tests.

        :param MakeMKVConFactoryArg: Constructor args for makemkvcon.
        :param XorrisofsFactoryArg: Constructor args for xorrisofs.
        :returns: The command map.

        """
        Map = BDMakeMKVConArchiveSubprocessMapFactory(
            MakeMKVConFactoryArg, XorrisofsFactoryArg
        )
        PatchedSubprocessFactory(Map)
        return Map

    return makeCombinedSubprocess


@pytest.fixture
def PatchedTVBDMakeMKVConArchiveSubprocess(
        PatchedBDMakeMKVConArchiveSubprocessFactory,
        TVBDTree,
        TVMakeMKVTree,
        TVTracks,
        DefaultConfig,
) -> Dict[str, common.MockSubprocess]:
    """Patch subprocess.run for archiver tests using defaults.

    :param PatchBDMakemKVConArchiveSubprocessFactory: Patcher.
    :param TVBDTree: TV BD object for archiver tests.
    :param TVMakeMKVTree: TV decrypted BD object for archiver tests.
    :param TVTracks: TV tracks for archiver tests.
    :param DefaultConfig: Default Config for archiver tests.
    :returns: The command map.

    """
    return PatchedBDMakeMKVConArchiveSubprocessFactory(
        MakeMKVConFactoryArg=(TVBDTree, TVTracks),
        XorrisofsFactoryArg=TVMakeMKVTree,
    )


@pytest.fixture
def PatchedMovieBDMakeMKVConArchiveSubprocess(
        PatchedBDMakeMKVConArchiveSubprocessFactory,
        MovieBDTree,
        MovieMakeMKVTree,
        MovieTracks,
        DefaultConfig,
) -> Dict[str, common.MockSubprocess]:
    """Patch subprocess.run for archiver tests using defaults.

    :param PatchBDMakemKVConArchiveSubprocessFactory: Patcher.
    :param MovieBDTree: Movie BD object for archiver tests.
    :param MovieMakeMKVTree: Movie decrypted BD object for archiver tests.
    :param MovieTracks: Movie tracks for archiver tests.
    :param DefaultConfig: Default Config for archiver tests.
    :returns: The command map.

    """
    return PatchedBDMakeMKVConArchiveSubprocessFactory(
        MakeMKVConFactoryArg=(MovieBDTree, MovieTracks),
        XorrisofsFactoryArg=MovieMakeMKVTree,
    )


@pytest.fixture
def RipSubprocessMapFactory(
        CDParanoiaSubprocessMapFactory,
) -> Callable[[common.MockCDParanoiaSubprocessConstructorArg], Dict[str, Any]]:
    """Return a factory to create a command map for ripper tests.

    :param CDParanoiaSubprocessMapFactory: Factory for cdparanoia MockCommand.
    :returns: A factory to generate the MockCommand dictionary.

    """
    return CDParanoiaSubprocessMapFactory


@pytest.fixture
def PatchedRipSubprocessFactory(
        PatchedCDParanoiaSubprocessFactory,
) -> Callable[[common.MockCDParanoiaSubprocessConstructorArg], None]:
    """Return a factory to patch subprocess.run for ripper tests.

    :param PatchedCDParanoiaSubprocessFactory: Factory to patch subprocess.run.

    :returns: Patches subprocess.run for ripper tests.

    """
    return PatchedCDParanoiaSubprocessFactory


@pytest.fixture
def PatchedDefaultRipSubprocess(
        PatchedDefaultCDParanoiaSubprocess,
) -> None:
    """Patch subprocess.run with defaults for ripper tests.

    :param PatchedDefaultCDParanoiaSubprocess: Patcher.
    :returns: Patches subprocess.run for ripper tests.

    """
    pass


@pytest.fixture
def BDDDRipSubprocessMapFactory(
        DDSubprocessMapFactory,
        BlockdevSubprocessMapFactory,
        XorrisofsSubprocessMapFactory,
        MkudffsSubprocessMapFactory,
) -> Callable[[common.MockDDSubprocessConstructorArg], Dict[str, Any]]:
    """Return a factory to create a command map for BD ripper tests.

    :param DDSubprocessMapFactory: Factory for dd MockCommand.
    :param BlockdevSubprocessMapfactory: Factory for blockdev MockCommand.
    :returns: A factory to generate the MockCommand dictionary.

    """
    def makeSubprocessMapFactory(
            DDFactoryArg: common.MockDDSubprocessConstructorArg,
            XorrisofsFactoryArg: common.MockXorrisofsSubprocessConstructorArg,
    ):
        """Generate a command map for BD ripper tests.

        :param DDFactoryArg: Constructor argument for dd.
        :param XorrisofsFactoryArg: Constructor argument for xorrisofs.
        :returns: A comamnd map for transcoder tests.

        """
        Result = dict()
        for Factory, FactoryArg in zip(
                [
                    DDSubprocessMapFactory,
                    BlockdevSubprocessMapFactory,
                    XorrisofsSubprocessMapFactory,
                    MkudffsSubprocessMapFactory,
                ],
                [
                    DDFactoryArg,
                    None,
                    XorrisofsFactoryArg,
                    None,
                ],
        ):
            Map = Factory(FactoryArg) if FactoryArg else Factory()
            Result.update(Map)
        return Result

    return makeSubprocessMapFactory


@pytest.fixture
def PatchedBDDDRipSubprocessFactory(
        PatchedSubprocessFactory,
        BDDDRipSubprocessMapFactory,
) -> Callable[[common.MockDDSubprocessConstructorArg], None]:
    """Return a factory to patch subprocess.run for BD ripper tests.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run.
    :param BDDDRipSubprocessMapFactory: Factory to create command map.

    :returns: Patches subprocess.run for BD ripper tests.

    """
    def makeCombinedSubprocess(
            DDFactoryArg: common.MockDDSubprocessConstructorArg,
            XorrisofsFactoryArg: common.MockXorrisofsSubprocessConstructorArg,
    ) -> None:
        """Patch subprocess.run for BD ripper tests.

        :param DDFactoryArg: Constructor args for dd
        :param XorrisofsFactoryArg: Constructor args for xortrisofs
        :returns: Patches subprocess.run for BD ripper tests.

        """
        Map = BDDDRipSubprocessMapFactory(
            DDFactoryArg, XorrisofsFactoryArg
        )
        PatchedSubprocessFactory(Map)

    return makeCombinedSubprocess


@pytest.fixture
def PatchedTVBDDDRipSubprocess(
        PatchedTVDDSubprocess,
) -> None:
    """Patch subprocess.run with data for tv disc tests.

    :param PatchedMovieDDSubprocess: Patcher.
    :returns: Patches subprocess.run for ripper tests.

    """
    pass


@pytest.fixture
def PatchedMovieBDDDRipSubprocess(
        PatchedMovieDDSubprocess,
) -> None:
    """Patch subprocess.run with data for movie disc tests.

    :param PatchedDefaultDDSubprocess: Patcher.
    :returns: Patches subprocess.run for ripper tests.

    """
    pass


@pytest.fixture
def BDMakeMKVConRipSubprocessMapFactory(
        MakeMKVConSubprocessMapFactory,
        XorrisofsSubprocessMapFactory,
        MkudffsSubprocessMapFactory,
) -> Callable[
    [
        common.MockMakeMKVConSubprocessConstructorArg,
        common.MockXorrisofsSubprocessConstructorArg,
    ],
    Dict[str, Any]
]:
    """Return a factory to create a command map for BD ripper tests.

    :param MakeMKVConSubprocessMapFactory: Factory for makemkvcon MockCommand.
    :param XorrisofsSubprocessMapFactory: Factory for xorrisofs subprocess map
    :param MkudffsSubprocessMapFactory: Factory for mkudffs subprocess map
    :returns: A factory to generate the MockCommand dictionary.

    """
    def makeSubprocessMapFactory(
            MakeMKVConFactoryArg: common.MockMakeMKVConSubprocessConstructorArg,
            XorrisofsFactoryArg: common.MockXorrisofsSubprocessConstructorArg,
    ):
        """Generate a command map for BD ripper tests.

        :param MakeMKVConFactoryArg: Constructor argument for makemkvcon.
        :returns: A comamnd map for transcoder tests.

        """

        Result = dict()
        for Factory, FactoryArg in zip(
                [
                    MakeMKVConSubprocessMapFactory,
                    XorrisofsSubprocessMapFactory,
                    MkudffsSubprocessMapFactory,
                ],
                [
                    MakeMKVConFactoryArg,
                    XorrisofsFactoryArg,
                    None,
                ],
        ):
            Map = Factory(FactoryArg) if FactoryArg else Factory()
            Result.update(Map)
        return Result

    return makeSubprocessMapFactory


@pytest.fixture
def PatchedBDMakeMKVConRipSubprocessFactory(
        PatchedSubprocessFactory,
        BDMakeMKVConRipSubprocessMapFactory,
) -> Callable[
    [
        common.MockMakeMKVConSubprocessConstructorArg,
        common.MockXorrisofsSubprocessConstructorArg
    ], None
]:
    """Return a factory to patch subprocess.run for BD ripper tests.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run.
    :param BMakeMKVConDRipSubprocessMapFactory: Factory to create command map.

    :returns: Patches subprocess.run for BD ripper tests.

    """
    def makeCombinedSubprocess(
            MakeMKVConFactoryArg: common.MockMakeMKVConSubprocessConstructorArg,
            XorrisofsFactoryArg: common.MockMakeMKVConSubprocessConstructorArg,
    ) -> None:
        """Patch subprocess.run for BD ripper tests.

        :param MakeMKVConFactoryArg: Constructor args for makemkvcon
        :param XorrisofsFactoryArg: Constructor args for xorrisofs
        :returns: Patches subprocess.run for BD ripper tests.

        """
        Map = BDMakeMKVConRipSubprocessMapFactory(
            MakeMKVConFactoryArg, XorrisofsFactoryArg
        )
        PatchedSubprocessFactory(Map)

    return makeCombinedSubprocess


@pytest.fixture
def PatchedTVBDMakeMKVConRipSubprocess(
        PatchedBDMakeMKVConRipSubprocessFactory,
        TVBDTree,
        TVMakeMKVTree,
        TVTracks,
        DefaultConfig,
) -> None:
    """Patch subprocess.run for ripper tests using tv data.

    :param PatchBDMakeMKVConRipSubprocessFactory: Patcher.
    :param TVBDTree: TV BD object for archiver tests.
    :param TVMakeMKVTree: TV decrypted BD object for archiver tests.
    :param TVTracks: TV tracks for archiver tests.
    :param DefaultConfig: Default Config for archiver tests.
    :returns: The command map.

    """
    return PatchedBDMakeMKVConRipSubprocessFactory(
        MakeMKVConFactoryArg=(TVBDTree, TVTracks),
        XorrisofsFactoryArg=TVMakeMKVTree,
    )


@pytest.fixture
def PatchedMovieBDMakeMKVConRipSubprocess(
        PatchedBDMakeMKVConRipSubprocessFactory,
        MovieBDTree,
        MovieMakeMKVTree,
        MovieTracks,
        DefaultConfig,
) -> None:
    """Patch subprocess.run for ripper tests using movie data.

    :param PatchBDMakeMKVConRipSubprocessFactory: Patcher.
    :param MovieBDTree: Movie BD object for archiver tests.
    :param MovieMakeMKVTree: Movie decrypted BD object for archiver tests.
    :param MovieTracks: Movie tracks for archiver tests.
    :param DefaultConfig: Default Config for archiver tests.
    :returns: The command map.

    """
    return PatchedBDMakeMKVConRipSubprocessFactory(
        MakeMKVConFactoryArg=(MovieBDTree, MovieTracks),
        XorrisofsFactoryArg=MovieMakeMKVTree,
    )


@pytest.fixture
def TranscodeSubprocessMapFactory(
        CDParanoiaSubprocessMapFactory,
        FlacSubprocessMapFactory,
) -> Callable[
    [
        common.MockCDParanoiaSubprocessConstructorArg,
        common.MockFlacSubprocessConstructorArg,
    ],
    Dict[str, Any]
]:
    """Return a factory to create a command map for transcoder tests.

    :param CDParanoiaSubprocessMapFactory: Factory for cdparanoia command map.
    :param FlacSubprocessMapFactory: Factory for flac command map.
    :returns: A factory to generate the MockSubprocess dictionary.

    """
    def makeSubprocessMapFactory(
            CDParanoiaFactoryArg: common.MockCDParanoiaSubprocessConstructorArg,
            FlacFactoryArg: common.MockFlacSubprocessConstructorArg,
    ):
        """Generate a command map for transcoder tests.

        :param CDParanoiaFactoryArg: Constructor argument for cdparanoia.
        :param FlacFactoryArg: Constructor argument for flac
        :returns: A comamnd map for transcoder tests.

        """
        Result = dict()
        for Factory, FactoryArg in zip(
                [
                    CDParanoiaSubprocessMapFactory,
                    FlacSubprocessMapFactory,
                ],
                [
                    CDParanoiaFactoryArg, FlacFactoryArg,
                ],
        ):
            Map = Factory(FactoryArg)
            Result.update(Map)
        return Result

    return makeSubprocessMapFactory


@pytest.fixture
def PatchedTranscodeSubprocessFactory(
        PatchedSubprocessFactory,
        TranscodeSubprocessMapFactory,
) -> Callable[
    [
        common.MockCDParanoiaSubprocessConstructorArg,
        common.MockFlacSubprocessConstructorArg
    ],
    None
]:
    """Return a factory to patch subprocess.run for transcoder tests.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run.
    :param TranscoderSubprocessMapFactory: Factory to create command map.

    :returns: Patches subprocess.run for transcoder tests.

    """
    def makeCombinedSubprocess(
            CDParanoiaFactoryArg: common.MockCDParanoiaSubprocessConstructorArg,
            FlacFactoryArg: common.MockFlacSubprocessConstructorArg,
    ) -> None:
        """Patch subprocess.run for transcoder tests.

        :param CDParanoiaFactoryArg: Constructor args for cdparanoia.
        :param FlacFactoryArg: Constructor args for flac.
        :returns: Patches subprocess.run for transcoder tests.

        """
        Map = TranscodeSubprocessMapFactory(
            CDParanoiaFactoryArg, FlacFactoryArg,
        )
        PatchedSubprocessFactory(Map)

    return makeCombinedSubprocess


@pytest.fixture
def PatchedDefaultTranscodeSubprocess(
        PatchedTranscodeSubprocessFactory,
        DefaultDiscID,
) -> None:
    """Patch subprocess.run for transcoder tests using defaults.

    :param PatchesTranscoderSubprocessFactory: Patcher.
    :param DefaultDiscID: Default track info for transcoder tests.
    :returns: Patches subprocess.run for transcoder tests.

    """
    PatchedTranscodeSubprocessFactory(
        CDParanoiaFactoryArg=DefaultDiscID.tracks,
        FlacFactoryArg=[],
    )


@pytest.fixture
def TagSubprocessMapFactory(
        CDParanoiaSubprocessMapFactory,
        FlacSubprocessMapFactory,
        MetaFlacSubprocessMapFactory,
) -> Callable[
    [
        common.MockCDParanoiaSubprocessConstructorArg,
        common.MockFlacSubprocessConstructorArg,
        common.MockMetaFlacSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to create a command map for tagger tests.

    :param CDParanoiaSubprocessMapFactory: Factory for cdparanoia command map.
    :param FlacSubprocessMapFactory: Factory for flac command map.
    :param MetaFlacSubprocessMapFactory: Factory for metaflac command map.
    :returns: A factory to generate the command dictionary.

    """
    def makeSubprocessMapFactory(
            CDParanoiaFactoryArg: common.MockCDParanoiaSubprocessConstructorArg,
            FlacFactoryArg: common.MockFlacSubprocessConstructorArg,
            MetaFlacFactoryArg: common.MockMetaFlacSubprocessConstructorArg,
    ) -> Dict[str, common.MockSubprocess]:
        """Generate a command map for tagger tests.

        :param CDParanoiaFactoryArg: Constructor argument for cdparanoia.
        :param FlacFactoryArg: Constructor argument for flac
        :param MetaFlacFactoryArg: Constructor argument for metaflac
        :returns: A comamnd map for tagger tests.

        """
        Result = dict()
        for Factory, FactoryArg in zip(
                [
                    CDParanoiaSubprocessMapFactory,
                    FlacSubprocessMapFactory,
                    MetaFlacSubprocessMapFactory,
                ],
                [
                    CDParanoiaFactoryArg, FlacFactoryArg, MetaFlacFactoryArg
                ],
        ):
            Map = Factory(FactoryArg)
            Result.update(Map)
        return Result

    return makeSubprocessMapFactory


@pytest.fixture
def PatchedTagSubprocessFactory(
        PatchedSubprocessFactory,
        TagSubprocessMapFactory,
) -> Callable[
    [
        common.MockCDParanoiaSubprocessConstructorArg,
        common.MockFlacSubprocessConstructorArg,
        common.MockMetaFlacSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to patch subprocess.run for tagger tests.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run.
    :param TagSubprocessMapFactory: Factory to create command map.

    :returns: A factory to patch subprocess.run for tagger tests.

    """
    def makeCombinedSubprocess(
            CDParanoiaFactoryArg: common.MockCDParanoiaSubprocessConstructorArg,
            FlacFactoryArg: common.MockFlacSubprocessConstructorArg,
            MetaFlacFactoryArg: common.MockMetaFlacSubprocessConstructorArg,
    ) -> Dict[str, common.MockSubprocess]:
        """Patch subprocess.run for tagger tests.

        :param CDParanoiaFactoryArg: Constructor args for cdparanoia.
        :param FlacFactoryArg: Constructor args for flac.
        :param MetaFlacFactoryArg: Constructor args for metaflac.
        :returns: The command map.

        """
        Map = TagSubprocessMapFactory(
            CDParanoiaFactoryArg, FlacFactoryArg, MetaFlacFactoryArg
        )
        PatchedSubprocessFactory(Map)
        return Map

    return makeCombinedSubprocess


@pytest.fixture
def PatchedDefaultTagSubprocess(
        PatchedTagSubprocessFactory,
        DefaultDiscID,
        DefaultTags,
) -> Dict[str, common.MockSubprocess]:
    """Patch subprocess.run for tagger tests using defaults.

    :param PatchedTagSubprocessFactory: Patcher.
    :param DefaultDiscID: Default track info for tagger tests.
    :param DefaultTags: Default tag info for tagger tests.
    :returns: The command map.

    """
    return PatchedTagSubprocessFactory(
        CDParanoiaFactoryArg=DefaultDiscID.tracks,
        FlacFactoryArg=[],
        MetaFlacFactoryArg=DefaultTags,
    )


@pytest.fixture
def PatchedDefaultTagDiscSubprocessFactory(
        PatchedTagSubprocessFactory,
        DefaultDiscID,
        DefaultCueTags,
) -> Dict[str, common.MockSubprocess]:
    """Return a factory to patch subprocess.run for tagger tests using defaults.

    :param PatchedTagSubprocessFactory: Patcher.
    :param DefaultDiscID: Default track info for tagger tests.
    :param DefaultCueTags: Default tag info for tagger tests.
    :returns: A factory to patch subprocess.run

    """
    def makeCommand(ArchivedPath: Path):
        """A factory to patch subprocess.run for tagger tests.

        :param ArchivedPath: The path to set in the cue sheet.
        :returns Patched subprocess.run.

        """
        return PatchedTagSubprocessFactory(
            CDParanoiaFactoryArg=DefaultDiscID.tracks,
            FlacFactoryArg=[],
            MetaFlacFactoryArg=DefaultCueTags(ArchivedPath),
        )

    return makeCommand


@pytest.fixture
def PatchedPyUdevFactory(
        DevicesFactory,
        monkeypatch,
        mocker,
) -> Callable[[Sequence[str], Sequence[str], Sequence[str]], None]:
    """Return a factory to patch PyUdev functionality

    :param DevicesFactory: A factory to generate MockDevice objects.
    :param monkeypatch: The patcher.
    :param mocker: pytest-mock mocker.
    :returns: A factory that patches pyudev functionality.

    """
    def makePatchedPyUdev(
            Names: Sequence[str],
            Nodes: Sequence[str],
            DiscTypes: Sequence[str],
    ) -> None:
        mocker.patch(
            'pyudev.Context', return_value = common.MockPyUdevContext(
                DevicesFactory(Names, Nodes, DiscTypes)
            )
        )
        monkeypatch.setattr(
            'pyudev.Monitor.from_netlink',
            lambda **kwargs: common.MockPyUdevMonitor()
        )
        mocker.patch(
            'pyudev.MonitorObserver', return_value = common.MockPyUdevObserver
        )

    return makePatchedPyUdev


@pytest.fixture
def PatchedDefaultPyUdev(
        PatchedPyUdevFactory,
        DefaultDevices,
) -> None:
    """Generate a default patched pyudev

    :param PatchedPyUdevFactory: A factory to generate PyUdev patchers.
    :param DefaultDevices: Default test data.
    :returns: Patches pyudev with default device information.

    """
    PatchedPyUdevFactory(
        DefaultDevices.Names, DefaultDevices.Nodes, DefaultDevices.Types
    )


@pytest.fixture
def PatchedDefaultBDPyUdev(
        PatchedPyUdevFactory,
        DefaultBDDevices,
) -> None:
    """Generate a default patched pyudev

    :param PatchedPyUdevFactory: A factory to generate PyUdev patchers.
    :param DefaultDevices: Default test data.
    :returns: Patches pyudev with default device information.

    """
    PatchedPyUdevFactory(
        DefaultBDDevices.Names, DefaultBDDevices.Nodes, DefaultBDDevices.Types
    )


@pytest.fixture
def PatchedEmptyPyUdev(
        PatchedPyUdevFactory,
) -> None:
    """Generate an empty patched pyudev

    :param PatchedPyUdevFactory: A factory to generate PyUdev patchers.
    :returns: Patches pyudev with empty device information.

    """
    PatchedPyUdevFactory([], [], [])


@pytest.fixture
def PatchedLoopOnlyPyUdev(
        PatchedPyUdevFactory,
) -> None:
    """Generate a patched pyudev that only returns a loopback device

    :param PatchedPyUdevFactory: A factory to generate PyUdev patchers.
    :returns: Patches pyudev with only loopback device information.

    """
    PatchedPyUdevFactory(['loop2'], ['/dev/loop2'], ['LOOP'])


@pytest.fixture
def PatchedDiscIDFactory(
        DiscIDFactory,
        monkeypatch,
) -> Callable[[bool, str], None]:
    """Return a factory that patches discid functionality.

    :param DiscIDFactory: Factory for DiscID.
    :param monkeypatch: The patcher.
    :returns: A factory to patch discid.

    """
    def makePatchedDiscID(
            DiscIDIncludeOptional: bool,
            DiscIDID: str,
    ) ->  None:
        """Patch discid functionality.

        :param DiscIDIncludeOptional: Whether to include optional data.
        :param DiscIDID: An id to return for patched routines.
        :returns: Patches discid functionality.
        """
        monkeypatch.setattr(
            'discid.read',
            lambda Device: DiscIDFactory(DiscIDIncludeOptional, DiscIDID)
        )

    return makePatchedDiscID


@pytest.fixture
def PatchedDefaultDiscID(
        PatchedDiscIDFactory,
        DefaultDiscID,
) -> None:
    """Patch default discid functionality.

    :param PatchedDiscIDFactory: A factory to patch discid.
    :param DefaultDiscID: Default test data.
    :returns: Patches discid with default test data.

    """
    PatchedDiscIDFactory(
        DiscIDIncludeOptional=True, DiscIDID=DefaultDiscID.id
    )


## Fixtures to mokeypatch sh.Command with various mock commands.


@pytest.fixture
def PatchedWhichFactory(
        monkeypatch,
) -> Callable[Concatenate[Path, ...], None]:
    """Return a factory to patch sh.which to always find tools.

    :param monkeypatch: The patcher.
    :returns: Patched sh.which.

    """
    def makePatchedWhich(HomeDir: Path, *Excludes):
        """Patch sh.which to always find tools in the test environment.

        :param HomeDir: Fake path in test environment.
        :param *Excludes: Any tools to *not* find.

        """
        def find(Tool: str) -> Path:
            if not Tool:
                raise sh.ErrorReturnCode_1(f'/usr/bin/which {Tool}', b'', b'')

            if Tool in Excludes:
                print(f'Not finding {Tool}')
                raise sh.ErrorReturnCode_1(f'/usr/bin/which {Tool}', b'', b'')
            print(f'Finding {Tool}')
            return HomeDir / 'bin' / Tool

        # Find all tools.
        monkeypatch.setattr('sh.which', lambda Tool: find(Tool))

    return makePatchedWhich

@pytest.fixture
def PatchedCommandFactory(
        CommandFactory,
        monkeypatch,
) -> Callable[[Dict[str, str]], None]:
    """Return a factory to patch sh.Command according to a dictionary.

    :param CommandFactory: Fixture to create MockCommands.
    :param monkeypatch: The patcher.
    :returns: Factory to patch sh.Command.

    """
    def makePatchedCommandFactory(
            Output: Dict[str, str],
    ) -> None:
        """Factory to patch sh.Command according to a dictionary.

        :param Output: Dictionary of command to string to use as output.
        :returns: Patches sh.Command according to the dictionary.
        """
        monkeypatch.setattr(
            'sh.Command',
            lambda Name: CommandFactory(Name, Output[Name])
        )

    return makePatchedCommandFactory


@pytest.fixture
def PatchedEjectCommand(
        PatchedCommandFactory
) -> None:
    """Patch the eject command to do nothing.

    :param PatchedCommandFactory: Factory to patch commands.
    :returns: Patches eject to do nothing.

    """
    PatchedCommandFactory({'eject': ''})


@pytest.fixture
def PatchedPassCommand(
        PatchedCommandFactory
) -> None:
    """Patch the pass command to return a password.

    :param PatchedCommandFactory: Factory to patch commands.
    :returns: Patches pass to return a password.

    """
    PatchedCommandFactory({'pass': 'password'})


@pytest.fixture
def PatchedUDisksCtlFactory(
        fs,
        monkeypatch,
) -> Callable[[Dict[str, str]], None]:
    """Return a factory to patch sh.udisksctl.

    :param fs: pyfakefs filesystem.
    :param monkeypatch: The patcher.
    :returns: Factory to patch sh.udisksctl.

    """

    def udisksctl(Tree: common.MockFSTree, LoopTree: common.MockFSTree, *Args):
        if Args[0] == 'mount':
            assert Args[1] == '-b'
            assert Args[3] == '-o'
            MountPoint = Args[5]
            if Args[2].startswith('/dev/loop'):
                assert Args[4] == 'rw'
                LoopTree.make(Path(MountPoint))
            else:
                Args[2].startswith('/dev/sr')
                assert Args[4] == 'ro'
                Tree.make(Path(MountPoint))
        elif Args[0] == 'unmount':
            assert Args[1] == '-b'
            if Args[2].startswith('/dev/loop'):
                LoopTree.rm()
            else:
                Tree.rm()
        elif Args[0] == 'loop-setup':
            assert Args[1] == '-f'
            File = Args[2]
            LoopTree.mountLoop(Path(File))
        elif Args[0] == 'loop-delete':
            assert Args[1] == '-b'
        else:
            raise RuntimeError(f'Unknown udisksctl operation {Args[0]}')

    def makePatchedUDisksCtl(
            Tree: common.MockFSTree, LoopTree: common.MockFSTree
    ) -> None:
        """Factory to patch sh.udisksctl to mount and unmount discs.

        :param Tree: Tree to create on normal mount
        :param Tree: Tree to create on loop mount (assumes UDF)
        :returns: Patches sh.Command to recognize udisksctl operations.
        """
        monkeypatch.setattr(
            'sh.udisksctl',
            lambda *Args: udisksctl(Tree, LoopTree, *Args)
        )

    return makePatchedUDisksCtl


## Fixtures to mokeypatch subprocess.run with various mock commands.


@pytest.fixture
def PatchedSubprocessFactory(
        fs,
        monkeypatch,
) -> Callable[[bool, str], None]:
    """Create  a factory to patch subprocess.run.

    :param fs: pyfakefs filesystem.
    :param monkeypatch: The patcher.
    :returns: A factory to patch subprocess.run.

    """
    def makePatchedSubprocess(
            SubprocessMap: Dict[str, Any],
    ) ->  None:
        """Factory to patch subprocess.run and subprocess.Popen.

        :param SubprocessMap: Map command path to MockSubprocess.
        :returns: Patches subprocess.run to run the MockSubprocess.

        """
        monkeypatch.setattr(
            'subprocess.run',
            lambda Args: SubprocessMap[Args[0]].run(Args)
        )
        monkeypatch.setattr(
            'subprocess.Popen',
            lambda Args, *Rest, **KWArgs: SubprocessMap[Args[0]].popen(
                Args, *Rest, **KWArgs
            )
        )

    return makePatchedSubprocess


@pytest.fixture
def EchoSubprocessMapFactory(
        EchoSubprocessFactory
) -> Callable[
    [],
    Dict[str, common.MockEchoSubprocess]
]:
    """Return a factory to create a command map for echo.

    :param EchoSubprocessFactory: Factory for echo MockSubprocess.
    :returns: A factory to generate the MockSubprocess dictionary.

    """
    def makeEchoSubprocessMap() -> Dict[str, common.MockEchoSubprocess]:
        """Create a command map for echo.

        :returns: Dictionary mapping echo command to a MockSubprocess.

        """
        Subprocess = EchoSubprocessFactory()
        return {
            '/usr/bin/echo': Subprocess,
        }

    return makeEchoSubprocessMap


@pytest.fixture
def PatchedEchoSubprocessFactory(
        PatchedSubprocessFactory,
        EchoSubprocessMapFactory,
) -> Callable[[], None]:
    """Return a factory to patch subprocess.run for echo.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run
    :param EchoSubprocessMapFactory: Factory to generate a command map.

    :returns: Factory to patch subprocess.run for echo.

    """
    def makePatchedEchoSubprocess() -> None:
        """Factory to patch subprocess.sh for echo.

        :returns: Patches subprocess.run for echo.

        """
        PatchedSubprocessFactory(EchoSubprocessMapFactory())
    return makePatchedEchoSubprocess


@pytest.fixture
def BlockdevSubprocessMapFactory(
        BlockdevSubprocessFactory
) -> Callable[
    [],
    Dict[str, common.MockBlockdevSubprocess]
]:
    """Return a factory to create a command map for blockdev.

    :param BlockdevSubprocessFactory: Factory for blockdev MockSubprocess.
    :returns: A factory to generate the MockSubprocess dictionary.

    """
    def makeBlockdevSubprocessMap() -> Dict[str, common.MockBlockdevSubprocess]:
        """Create a command map for blockdev.

        :returns: Dictionary mapping blockdev command to a MockSubprocess.

        """
        Subprocess = BlockdevSubprocessFactory()
        return {
            '/sbin/blockdev': Subprocess,
        }

    return makeBlockdevSubprocessMap


@pytest.fixture
def PatchedBlockdevSubprocessFactory(
        PatchedSubprocessFactory,
        BlockdevSubprocessMapFactory,
) -> Callable[[], None]:
    """Return a factory to patch subprocess.run for blockdev.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run
    :param BlockdevSubprocessMapFactory: Factory to generate a command map.

    :returns: Factory to patch subprocess.run for blockdev.

    """
    def makePatchedBlockdevSubprocess() -> None:
        """Factory to patch subprocess.sh for blockdev.

        :returns: Patches subprocess.run for blockdev.

        """
        PatchedSubprocessFactory(BlockdevSubprocessMapFactory())
    return makePatchedBlockdevSubprocess


@pytest.fixture
def CDParanoiaSubprocessMapFactory(
        CDParanoiaSubprocessFactory
) -> Callable[
    [common.MockCDParanoiaSubprocessConstructorArg],
    Dict[str, common.MockCDParanoiaSubprocess]
]:
    """Return a factory to create a command map for cdparanoia.

    :param CDParanoiaSubprocessFactory: Factory for cdparanoia MockSubprocess.
    :returns: A factory to generate the MockSubprocess dictionary.

    """
    def makeCDParanoiaSubprocessMap(
            CDTracks: common.MockCDParanoiaSubprocessConstructorArg,
    ) -> Dict[str, common.MockCDParanoiaSubprocess]:
        """Create a command map for cdparanoia.

        :param CDTracks: MockTracks to use with cdparanoia.
        :returns: Dictionary mapping cdparanoia command to a MockSubprocess.

        """
        assert CDTracks
        Subprocess = CDParanoiaSubprocessFactory(CDTracks)
        return {
            '/usr/bin/cdparanoia': Subprocess,
        }

    return makeCDParanoiaSubprocessMap


@pytest.fixture
def PatchedCDParanoiaSubprocessFactory(
        PatchedSubprocessFactory,
        CDParanoiaSubprocessMapFactory,
) -> Callable[[common.MockCDParanoiaSubprocessConstructorArg], None]:
    """Return a factory to patch subprocess.run for cdparanoia.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run
    :param CDParanoiaSubprocessMapFactory: Factory to generate a command map.

    :returns: Factory to patch subprocess.run for cdparanoia.

    """
    def makePatchedCDParanoiaSubprocess(
            CDTracks: common.MockCDParanoiaSubprocessConstructorArg,
    ) -> None:
        """Factory to patch subprocess.sh for cdparanoia.

        :param CDTracks: MockTracks to use as cdparanoia input.
        :returns: Patches subprocess.sh for cdparanoia.

        """
        PatchedSubprocessFactory(CDParanoiaSubprocessMapFactory(CDTracks))
    return makePatchedCDParanoiaSubprocess


@pytest.fixture
def PatchedDefaultCDParanoiaSubprocess(
        PatchedCDParanoiaSubprocessFactory,
        DefaultDiscID,
) -> None:
    """Patch subprocess.run for cdparanoia with test defaults.

    :param PatchedCDParanoiaSubprocessFactory: Patcher.
    :param DefaultDiscID: Default MockTracks to use as input to cdparanoia.

    :returns: Patches subprocess.run for cdparanoia.
    """
    PatchedCDParanoiaSubprocessFactory(DefaultDiscID.tracks)


@pytest.fixture
def PatchedMkudffsSubprocessFactory(
        PatchedSubprocessFactory,
        MkudffsSubprocessMapFactory,
) -> Callable[[], None]:
    """Return a factory to patch subprocess.run for mkudffs.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run
    :param MkudffsSubprocessMapFactory: Factory to generate a command map.

    :returns: Factory to patch subprocess.run for mkudffs.

    """
    def makePatchedMkudffsSubprocess() -> None:
        """Factory to patch subprocess.sh for mkudffs.

        :returns: Patches subprocess.sh for cdparanoia.

        """
        PatchedSubprocessFactory(MkudffsSubprocessMapFactory())
    return makePatchedMkudffsSubprocess


@pytest.fixture
def PatchedDefaultMkudffsSubprocess(
        PatchedMkudffsSubprocessFactory,
) -> None:
    """Patch subprocess.run for mkudffs with test defaults.

    :param PatchedMkudffsSubprocessFactory: Patcher.

    :returns: Patches subprocess.run for mkudffs.
    """
    PatchedMkudffsSubprocessFactory()


@pytest.fixture
def DDSubprocessMapFactory(
        DDSubprocessFactory
) -> Callable[
    [common.MockDDSubprocessConstructorArg],
    Dict[str, common.MockDDSubprocess]
]:
    """Return a factory to create a command map for dd.

    :param FFSubprocessFactory: Factory for dd MockSubprocess.
    :returns: A factory to generate the MockSubprocess dictionary.

    """
    def makeDDSubprocessMap(
            BD: common.MockBDTree,
    ) -> Dict[str, common.MockDDSubprocess]:
        """Create a command map for dd.

        :param BD: MockBDTree to use with dd
        :returns: Dictionary mapping dd command to a MockSubprocess.

        """
        assert BD
        Subprocess = DDSubprocessFactory(BD)
        return {
            '/usr/bin/dd': Subprocess,
        }

    return makeDDSubprocessMap


@pytest.fixture
def PatchedDDSubprocessFactory(
        PatchedSubprocessFactory,
        DDSubprocessMapFactory,
) -> Callable[[common.MockDDSubprocessConstructorArg], None]:
    """Return a factory to patch subprocess.run for dd.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run
    :param DDSubprocessMapFactory: Factory to generate a command map.

    :returns: Factory to patch subprocess.run for dd.

    """
    def makePatchedDDSubprocess(
            BDTree: common.MockBDTree,
    ) -> None:
        """Factory to patch subprocess.sh for dd.

        :param BD: MockBDTree to use as dd input.
        :returns: Patches subprocess.sh for dd.

        """
        PatchedSubprocessFactory(DDSubprocessMapFactory(BDTree))
    return makePatchedDDSubprocess


@pytest.fixture
def PatchedTVDDSubprocess(
        PatchedDDSubprocessFactory,
        TVBDTree,
) -> None:
    """Patch subprocess.run for dd with test defaults.

    :param PatchedDDSubprocessFactory: Patcher.
    :param TVBDTree: Default MockBDTree to use as input to dd.

    :returns: Patches subprocess.run for dd.
    """
    PatchedDDSubprocessFactory(TVBDTree)


@pytest.fixture
def PatchedMovieDDSubprocess(
        PatchedDDSubprocessFactory,
        MovieBDTree,
) -> None:
    """Patch subprocess.run for dd with test defaults.

    :param PatchedDDSubprocessFactory: Patcher.
    :param MovieBDTree: Default MockBDTree to use as input to dd.

    :returns: Patches subprocess.run for dd.
    """
    PatchedDDSubprocessFactory(MovieBDTree)


@pytest.fixture
def MakeMKVConSubprocessMapFactory(
        MakeMKVConSubprocessFactory
) -> Callable[
    [common.MockMakeMKVConSubprocessConstructorArg],
    Dict[str, common.MockMakeMKVConSubprocess]
]:
    """Return a factory to create a command map for makemkvcon.

    :param FFSubprocessFactory: Factory for makemkvcon MockSubprocess.
    :returns: A factory to generate the MockSubprocess dictionary.

    """
    def makeMakeMKVConSubprocessMap(
            BDTreeAndTracks: common.MockMakeMKVConSubprocessConstructorArg,
    ) -> Dict[str, common.MockMakeMKVConSubprocess]:
        """Create a command map for makemkvcon.

        :param BDTreeAndTracks: tuple[MockBDTree, list[VideoTracks]].
        :returns: Dictionary mapping dd command to a MockSubprocess.

        """
        assert BDTreeAndTracks
        assert BDTreeAndTracks[0]
        assert BDTreeAndTracks[1]
        Subprocess = MakeMKVConSubprocessFactory(BDTreeAndTracks)
        return {
            '/usr/bin/makemkvcon': Subprocess,
        }

    return makeMakeMKVConSubprocessMap


@pytest.fixture
def PatchedMakeMKVConSubprocessFactory(
        PatchedSubprocessFactory,
        MakeMKVConSubprocessMapFactory,
) -> Callable[[common.MockBDTree, list[VideoTrack]], None]:
    """Return a factory to patch subprocess.run for makemkvcon.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run
    :param MakeMKVConSubprocessMapFactory: Factory to generate a command map.

    :returns: Factory to patch subprocess.run for makemkvcon.

    """
    def makePatchedMakeMKVConSubprocess(
            BDTree: common.MockBDTree,
            Tracks: list[VideoTrack],
    ) -> None:
        """Factory to patch subprocess.sh for makemkvcon.

        :param BD: MockBDTree to use as makemkvcon input.
        :returns: Patches subprocess.sh for makemkvcon.

        """
        PatchedSubprocessFactory(
            MakeMKVConSubprocessMapFactory((BDTree, Tracks))
        )
    return makePatchedMakeMKVConSubprocess


@pytest.fixture
def PatchedTVMakeMKVConSubprocess(
        PatchedMakeMKVConSubprocessFactory,
        TVBDTree,
        TVTracks,
) -> None:
    """Patch subprocess.run for makemkvcon with test defaults.

    :param PatchedMakeMKVConSubprocessFactory: Patcher.
    :param TVBDTree: Default MockBDTree to use as input to makemkvcon.
    :param TVTracks: Default tracks to use as input to makemkvcon.

    :returns: Patches subprocess.run for makemkvcon.
    """
    PatchedMakeMKVConSubprocessFactory(TVBDTree, TVTracks)


@pytest.fixture
def PatchedMovieMakeMKVConSubprocess(
        PatchedMakeMKVConSubprocessFactory,
        MovieBDTree,
        MovieTracks,
) -> None:
    """Patch subprocess.run for makemkvcon with test defaults.

    :param PatchedMakeMKVConSubprocessFactory: Patcher.
    :param MovieBDTree: Default MockBDTree to use as input to makemkvcon.
    :param MovieTracks: Default tracks to use as input to makemkvcon.

    :returns: Patches subprocess.run for makemkvcon.
    """
    PatchedMakeMKVConSubprocessFactory(MovieBDTree, MovieTracks)


@pytest.fixture
def XorrisofsSubprocessMapFactory(
        XorrisofsSubprocessFactory
) -> Callable[
    [common.MockXorrisofsSubprocessConstructorArg],
    Dict[str, common.MockXorrisofsSubprocess]
]:
    """Return a factory to create a command map for xorrisofs.

    :param FFSubprocessFactory: Factory for xorrisofs MockSubprocess.
    :returns: A factory to generate the MockSubprocess dictionary.

    """
    def makeXorrisofsSubprocessMap(
            BD: common.MockMakeMKVConSubprocessConstructorArg
    ) -> Dict[str, common.MockXorrisofsSubprocess]:
        """Create a command map for xorrisofs.

        :param BD: MockBDTree to use with xorrisofs
        :returns: Dictionary mapping xorrisofs command to a MockSubprocess.

        """
        Subprocess = XorrisofsSubprocessFactory(BD)
        return {
            '/usr/bin/xorrisofs': Subprocess,
        }

    return makeXorrisofsSubprocessMap


@pytest.fixture
def PatchedXorrisofsSubprocessFactory(
        PatchedSubprocessFactory,
        XorrisofsSubprocessMapFactory,
) -> Callable[[common.MockXorrisofsSubprocessConstructorArg], None]:
    """Return a factory to patch subprocess.run for xorrisofs.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run
    :param XorrisofsSubprocessMapFactory: Factory to generate a command map.

    :returns: Factory to patch subprocess.run for xorrisofs.

    """
    def makePatchedXorrisofsSubprocess(
            BD: common.MockXorrisofsSubprocessConstructorArg
    ) -> None:
        """Factory to patch subprocess.sh for xorrisofs.

        :param BD: MockBDTree to use as xorrisofs input.
        :returns: Patches subprocess.sh for xorrisofs.

        """
        PatchedSubprocessFactory(XorrisofsSubprocessMapFactory(BD))
    return makePatchedXorrisofsSubprocess


@pytest.fixture
def PatchedTVXorrisofsSubprocess(
        PatchedXorrisofsSubprocessFactory,
        TVBDTree,
) -> None:
    """Patch subprocess.run for xorrisofs with tv data.

    :param PatchedXorrisofsSubprocessFactory: Patcher.
    :param TVBDTree: TV MockBDTree to use as input to xorrisofs.

    :returns: Patches subprocess.run for xorrisofs.
    """
    PatchedXorrisofsSubprocessFactory(TVBDTree)


@pytest.fixture
def PatchedMovieXorrisofsSubprocess(
        PatchedXorrisofsSubprocessFactory,
        MovieBDTree,
) -> None:
    """Patch subprocess.run for xorrisofs with movie data.

    :param PatchedXorrisofsSubprocessFactory: Patcher.
    :param MovieBDTree: Movie MockBDTree to use as input to xorrisofs.

    :returns: Patches subprocess.run for xorrisofs.
    """
    PatchedXorrisofsSubprocessFactory(MovieBDTree)


@pytest.fixture
def MkudffsSubprocessMapFactory(
        MkudffsSubprocessFactory
) -> Callable[
    [],
    Dict[str, common.MockMkudffsSubprocess]
]:
    """Return a factory to create a command map for mkudffs.

    :param FFSubprocessFactory: Factory for mkudffs MockSubprocess.
    :returns: A factory to generate the MockSubprocess dictionary.

    """
    def makeMkudffsSubprocessMap(
    ) -> Dict[str, common.MockMkudffsSubprocess]:
        """Create a command map for dd.

        :param BD: MockBDTree to use with dd
        :returns: Dictionary mapping dd command to a MockSubprocess.

        """
        Subprocess = MkudffsSubprocessFactory()
        return {
            '/usr/bin/mkudffs': Subprocess,
        }

    return makeMkudffsSubprocessMap


@pytest.fixture
def PatchedMkudffsSubprocessFactory(
        PatchedSubprocessFactory,
        MkudffsSubprocessMapFactory,
) -> Callable[[], None]:
    """Return a factory to patch subprocess.run for mkudffs.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run
    :param MkudffsSubprocessMapFactory: Factory to generate a command map.

    :returns: Factory to patch subprocess.run for mkudffs.

    """
    def makePatchedMkudffsSubprocess() -> None:
        """Factory to patch subprocess.sh for mkudffs.

        :returns: Patches subprocess.sh for mkudffs.

        """
        PatchedSubprocessFactory(MkudffsSubprocessMapFactory())
    return makePatchedMkudffsSubprocess


@pytest.fixture
def PatchedTVMkudffsSubprocess(
        PatchedMkudffsSubprocessFactory,
) -> None:
    """Patch subprocess.run for mkudffs with tv data..

    :param PatchedMkudffsSubprocessFactory: Patcher.

    :returns: Patches subprocess.run for mkudffs.
    """
    PatchedMkudffsSubprocessFactory()


@pytest.fixture
def PatchedMovieMkudffsSubprocess(
        PatchedMkudffsSubprocessFactory,
) -> None:
    """Patch subprocess.run for mkudffs with movie data.

    :param PatchedMkudffsSubprocessFactory: Patcher.

    :returns: Patches subprocess.run for mkudffs.
    """
    PatchedMkudffsSubprocessFactory()


@pytest.fixture
def FlacSubprocessMapFactory(
        FlacSubprocessFactory
) -> Callable[
    [common.MockFlacSubprocessConstructorArg],
    Dict[str, common.MockFlacSubprocess]
]:
    """Return a factory to create a command map for flac

    :param FlacSubprocessFactory: Factory to create flac MockSubprocess.
    :returns: A factory to generate the MockSubprocess dictionary.

    """
    def makeFlacSubprocessMap(
            FlacArg: common.MockCDParanoiaSubprocessConstructorArg
    ) -> Dict[str, common.MockFlacSubprocess]:
        """Create a command map for flac.

        :returns: Dictionary mapping flac command to a MockSubprocess.

        """
        assert len(FlacArg) == 0
        Subprocess = FlacSubprocessFactory()
        return {
            '/usr/bin/flac': Subprocess,
        }

    return makeFlacSubprocessMap


@pytest.fixture
def PatchedFlacSubprocessFactory(
        PatchedSubprocessFactory,
        FlacSubprocessMapFactory,
) -> Callable[[common.MockFlacSubprocessConstructorArg], None]:
    """Return a factory to patch subprocess.run for flac.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run
    :param FlacSubprocessMapFactory: Factory to generate a command map.

    :returns: Factory to patch subprocess.run for flac.

    """
    def makePatchedFlacSubprocess(
            FlacArg: common.MockFlacSubprocessConstructorArg
    ) -> None:
        """Factory to patch subprocess.sh for flac.

        :returns: Patches subprocess.sh for flac.

        """
        PatchedSubprocessFactory(FlacSubprocessMapFactory(FlacArg))

    return makePatchedFlacSubprocess


@pytest.fixture
def PatchedDefaultFlacSubprocess(
        PatchedFlacSubprocessFactory,
) -> None:
    """Patch subprocess.run for flac with test defaults.

    :param PatchedFlacSubprocessFactory: Patcher.

    :returns: Patches subprocess.run for flac.

    """
    PatchedFlacSubprocessFactory([])


@pytest.fixture
def MetaFlacSubprocessMapFactory(
        MetaFlacSubprocessFactory,
) -> Callable[
    [common.MockMetaFlacSubprocessConstructorArg],
    Dict[str, common.MockMetaFlacSubprocess]
]:
    """Return a factory to create a command map for metaflac

    :param MetaFlacSubprocessFactory: Factory to create metaflac MockSubprocess.
    :returns: A factory to generate the MockSubprocess dictionary.

    """
    def makeMetaFlacSubprocessMap(
            Tags: common.MockFlacSubprocessConstructorArg,
    ) -> Dict[str, common.MockMetaFlacSubprocess]:
        """Create a command map for metaflac.

        :param Tags: Sequence of tag dictionaries to use a metaflac output.
        :returns: Dictionary mapping metaflac command to a MockSubprocess.

        """
        assert Tags
        Subprocess = MetaFlacSubprocessFactory(Tags)
        return {
            '/usr/bin/metaflac': Subprocess,
        }

    return makeMetaFlacSubprocessMap


@pytest.fixture
def PatchedMetaFlacSubprocessFactory(
        PatchedSubprocessFactory,
        MetaFlacSubprocessMapFactory,
) -> Callable[[common.MockFlacSubprocessConstructorArg], None]:
    """Return a factory to patch subprocess.run for metaflac.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run
    :param MetaFlacSubprocessMapFactory: Factory to generate a command map.

    :returns: Factory to patch subprocess.run for metaflac.

    """
    def makePatchedMetaFlacSubprocess(
            Tags: common.MockFlacSubprocessConstructorArg
    ) -> None:
        """Factory to patch subprocess.sh for metaflac.

        :param Tags: Sequence of tag dictionaries to use a metaflac output.
        :returns: Patches subprocess.sh for metaflac.

        """
        PatchedSubprocessFactory(MetaFlacSubprocessMapFactory(Tags))

    return makePatchedMetaFlacSubprocess


@pytest.fixture
def PatchedDefaultMetaFlacSubprocess(
        PatchedMetaFlacSubprocessFactory,
        DefaultTags,
) -> None:
    """Patch subprocess.run for metaflac with test defaults.

    :param PatchedMetaFlacSubprocessFactory: Patcher.

    :returns: Patches subprocess.run for metaflac.

    """
    PatchedMetaFlacSubprocessFactory(DefaultTags)


@pytest.fixture
def SplinterBrowserFactory() -> Callable[[str], common.MockSplinterBrowser]:
    """Return a factory to create a MockSplinterBrowser.

    :returns: A factory to generate MockSplinterBrowser objects.
    """
    def makeCommand(
            driver_name: str,
    ) -> common.MockSplinterBrowser:
        """Generate MockSplinterBrowser objects.

        :param DriverName: The splinter driver to  use.
        :returns: A MockSplinterBrowser.
        """
        return common.MockSplinterBrowser(
            driver_name,
        )

    return makeCommand


@pytest.fixture
def DefaultSplinterBrowser(
        SplinterBrowserFactory
) -> Callable[[str], common.MockSplinterBrowser]:
    """Create a default MockSplinterBrowser.

    :param SplinterBrowserFactory: Factory to create MockSplinterBrowser.
    :returns: A MockSplinterBrowser with test defaults.
    """
    return SplinterBrowserFactory()


@pytest.fixture
def PatchedSplinterBrowserFactory(
        monkeypatch,
        SplinterBrowserFactory,
) -> Callable[[List[str]], None]:
    """Return a factory to patch splinter.Browser to log actions.

    :param monkeypatch: The pathcher.
    :param SplinterBrowserFactory: Factory to create a browser
    :returns: Factory to patch splinter.Browser.

    """
    def makePatchedSplinterBrowser(
            Log: List[str]
    ) -> None:
        """Factory to patch splinter.Browser to log actions.

        :param Log: Sequence in which to log actions.
        :returns: Patches splinter.Browser to log actions.

        """
        monkeypatch.setattr(
            'splinter.Browser',
            lambda DriverName:
            SplinterBrowserFactory(
                DriverName,
            ).addLog(Log)
        )

    return makePatchedSplinterBrowser


@pytest.fixture(autouse=True)
def PatchedDarttVersion(
        monkeypatch
) -> Callable[[str], None]:
    """Return a factory to patch importlib.metadata.version to return a version.

    :param monkeypatch: The pathcher.
    :returns: Factory to patch import.metadata.version.

    """
    monkeypatch.setattr(
        importlib.metadata,
        'version',
        lambda PackageName: '1.0.1'
    )


@pytest.fixture(autouse=True)
def PatchedRmtree(monkeypatch) -> None:
    """Always patch tempfile._rmtree due to a bug interacting with pyfakefs.

    :param monkeypatch: The pathcher.

    """
    monkeypatch.setattr(
        'tempfile._rmtree', lambda Tree, **KWArgs: common.removeDirectoryTree(Tree)
    )
