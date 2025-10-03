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

import ast
import copy
import itertools
from pathlib import Path
import pytest
import sh
import tomllib
from typing import Callable, Dict, List, Sequence

from dartt.config import Config


def getValueKey(
        Value: str,
        Seq: Sequence[str]
) -> str:
    Keys = [ f'{K}' for K,V in enumerate(Seq) if V == Value ]
    if Keys:
        return Keys[0]
    return ''


def config_gen_test_product(TestValues: Dict[str, List]) -> List[List]:
    # Each map entry is a list of values to be tested.  For each such list,
    # iterate over its contents holding the other lists to their first element.
    # This is like a Cartesian product if each of the other lists not being
    # iterated were size one.

    NameList = [Name for Name in TestValues.keys()]
    ValuesList = [
        Values for Values in map(lambda Name: TestValues[Name], NameList)
    ]

    print(f'NameList: {NameList}')
    print(f'ValuesList: {ValuesList}')

    OuterResult = []

    def singleElementLists(ValuesList: list):
        return [list((Values[0],)) for Values in ValuesList]

    def filterTuple(OuterTuple: tuple):
        return False

    for Num, Name in enumerate(NameList):
        BeforeNames = NameList[:Num]
        Before = singleElementLists(ValuesList[:Num])
        print(f'BeforeNames: {BeforeNames}')
        print(f'Before: {Before}')
        Values = ValuesList[Num]
        print(f'Name: {Name} {Num}')
        print(f'Values: {Values}')
        AfterNames = NameList[Num+1:]
        After = singleElementLists(ValuesList[Num+1:])
        print(f'AfterNames: {AfterNames}')
        print(f'After: {After}')

        TestValues = Before
        TestValues.append(Values)
        TestValues += After

        print(f'TestValues: {TestValues}')

        Product = [Combo for Combo in itertools.product(*TestValues)]
        print(f'Product: {Product}')

        TestSet = list()
        for OuterTuple in Product:
            if filterTuple(OuterTuple):
                continue
            # Flatten the inner tuples.
            TestVector = [Element for Tuple in OuterTuple for Element in Tuple]
            TestSet.append(TestVector)
        print(f'TestSet: {TestSet}')

        OuterResult += TestSet

    print(f'OuterResult: {OuterResult}')
    return OuterResult


@pytest.fixture
def ConfigDict(
        request
):
    return {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/dartt/password"],
        },
        'base_output_dir': '/home/me',
        'audio': {
            'quality': 'High',
            'archiver': '/usr/bin/cdparanoia',
            'archive_transcoder': '/usr/bin/flac',
            'archive_output_dir': '/home/me/archive/audio',
            'ripper': '/usr/bin/cdparanoia',
            'ripper_delay': '3',
            'ripper_args': ['-o', '10'],
            'transcoder': '/usr/bin/oggenc',
            'transcode_output_dir': '/home/me/music',
            'tagger': '/usr/bin/metaflac',
        },
        'video': {
            'quality': 'Low',
            'archiver': '/usr/bin/dd',
            'tv': {
                'archive_output_dir': '/home/me/archive/video/tv',
                'transcode_output_dir': '/home/me/video/tv',
            },
            'movie': {
                'archive_output_dir': '/home/me/archive/video/movies',
                'transcode_output_dir': '/home/me/video/movies',
            },
            'archive_transcoder': '/usr/bin/cp',
            'archive_mode': 'udf',
            'ripper': '/usr/bin/makemkvcon',
            'rip_mode': 'directory',
            'transcoder': '/usr/bin/ln',
            'tagger': '',
        }
    }


@pytest.fixture
def ConfigInputSequence(
        request
):
    return [
        '',  # Default config path
        '',  # Default musicbrainz user
        '',  # Default base directory
        '',  # Default audio archiver
        '',  # Default audio archive transcoder
        '',  # Default audio archive path
        '',  # Default ripper
        '5', # Audio ripper delay
        '-o 20', # Audio ripper args
        '',  # Default audio transcoder
        getValueKey('Low', Config.qualities()), # Audio quality
        '',  # Default audio transcode path
        '',  # Default audio tagger
        '1',  # dd video archiver
        '',  # default video archive transcoder
        '',  # Default video archive tv path
        '',  # Default video archive movie path
        '',  # default video archive mode
        '',  # Default video ripper
        '',  # Default video rip mode
        '',  # Default video transcoder
        getValueKey('High', Config.qualities()), # Video quality
        '',  # Default video transcode tv path
        '',  # Default video transcode movie path
        # '',  # No ask about video tagger
    ]


@pytest.mark.parametrize(
    'MusicbrainzUser, MusicbrainzPasswordCmd, ExpectedMusicbrainzUser, '
    'ExpectedMusicbrainzPasswordCmd,'
    'ConfigSubpath, ExpectedConfigSubpath,'
    'AudioQuality, ExpectedAudioQuality,'
    'AudioArchiver, ExpectedAudioArchiver,'
    'AudioArchiveTranscoder, ExpectedAudioArchiveTranscoder,'
    'AudioRipper, ExpectedAudioRipper,'
    'AudioRipperDelay, ExpectedAudioRipperDelay,'
    'AudioRipperArgs, ExpectedAudioRipperArgs,'
    'AudioArchiveSubpath, ExpectedAudioArchiveSubpath,'
    'AudioTranscoder, ExpectedAudioTranscoder,'
    'AudioTranscodeSubpath, ExpectedAudioTranscodeSubpath,'
    'AudioTagger, ExpectedAudioTagger,'
    'VideoQuality, ExpectedVideoQuality,'
    'VideoArchiver, ExpectedVideoArchiver,'
    'VideoArchiveTranscoder, ExpectedVideoArchiveTranscoder,'
    'Xorrisofs, Mkudffs, VideoArchiveMode, VideoRipMode,'
    'VideoRipper, ExpectedVideoRipper,'
    'TVArchiveSubpath, ExpectedTVArchiveSubpath,'
    'MovieArchiveSubpath, ExpectedMovieArchiveSubpath,'
    'VideoTranscoder, ExpectedVideoTranscoder,'
    'TVTranscodeSubpath, ExpectedTVTranscodeSubpath,'
    'MovieTranscodeSubpath, ExpectedMovieTranscodeSubpath,'
    'VideoTagger, ExpectedVideoTagger,',

    config_gen_test_product(
        {
            # Musicbrainz
            'musicbrainz': [
                ('', '', '', ''),
                ('dartt', '', 'dartt', ["pass", "musicbrainz.org/password"]),
                ('dartt', '["otherpass", "mbpass"]', 'dartt', ["otherpass",
                                                               "mbpass"]),
                ('dartt', '["otherpass", {"test": "bogus"}, "mbpass"]', 'dartt',
                 ["pass", "musicbrainz.org/password"]),
                ('dartt', 'not non-python code', 'dartt',
                 ["pass", "musicbrainz.org/password"])
            ],
            # Config subpath
            'config_subpath': (
                [ ('', str(Config.defaultUserConfigSubpath())) ] +
                [ (str(P), str(P)) for P in Config.userConfigSearchSubpaths() ]
            ),
            # Audio quality
            'audio_quality': (
                [ ('', Config.defaultQuality()) ] +
                [ (Quality, Quality) for Quality in Config.qualities() ]
            ),
            # Audio archiver
            'audio_archiver': (
                [ ('', Config.defaultAudioArchiver()) ] +
                [ (Archiver, Archiver) for Archiver in Config.audioArchivers() ]
            ),
            # Audio archive transcoder
            'audio_archive_transcoder': (
                [ ('', Config.defaultAudioArchiveTranscoder()) ] +
                [ (Transcoder, Transcoder)
                  for Transcoder in Config.audioArchiveTranscoders() ]
            ),
            # Audio ripper
            'audio_ripper': (
                [ ('', Config.defaultAudioRipper()) ] +
                [ (Ripper, Ripper) for Ripper in Config.audioRippers() ]
            ),
            # Audio ripper delay
            'audio_ripper_delay': (
                [ ('', Config.defaultAudioRipperDelay()) ] +
                [ (str(Config.defaultAudioRipperDelay()),
                   str(Config.defaultAudioRipperDelay())) ]
            ),
            # Audio ripper args
            'audio_ripper_args': (
                [ ('', []) ] +
                [ ('-o 10', ['-o', '10']) ]
            ),
            # Audio archive
            'audio_archive_subpath': [
                ('', str(Config.defaultAudioArchiveSubpath())),
                (str(Config.defaultAudioArchiveSubpath()),
                 str(Config.defaultAudioArchiveSubpath()))
            ],
            # Audio transcoder
            'audio_transcoder': (
                [ ('', Config.defaultAudioTranscoder()) ] +
                [ (Coder, Coder) for Coder in Config.audioTranscoders() ]
            ),
            # Audio transcode subpath
            'audio_transcode_subpath': [
                ('', str(Config.defaultAudioTranscodeSubpath())),
                (str(Config.defaultAudioTranscodeSubpath()),
                 str(Config.defaultAudioTranscodeSubpath()))
            ],
            # Audio tagger
            'audio_tagger': (
                [
                    ('', Config.getDefaultAudioTagger(
                        Config.defaultAudioTranscoder())
                     )
                ] +
                [ (Tagger, Tagger) for Tagger in Config.audioTaggers() ]
            ),
            # Video quality
            'video_quality': (
                [ ('', Config.defaultQuality()) ] +
                [ (Quality, Quality) for Quality in Config.qualities() ]
            ),
            # Video archiver
            'video_archiver': (
                [ ('', Config.defaultVideoArchiver()) ] +
                [ (Archiver, Archiver) for Archiver in Config.videoArchivers() ]
            ),
            # Video archive transcoder
            'video_archive_transcoder': (
                [ ('', Config.defaultVideoArchiveTranscoder()) ] +
                [ (Transcoder, Transcoder)
                  for Transcoder in Config.videoArchiveTranscoders() ]
            ),
            # xorrisofs found, mkudffs found, video archive mode, video rip mode
            'video_archive_mode': [
                ('', '', '', ''),
                ('', '', 'directory', 'directory'),
                ('', '', 'directory', 'tracks'),
                ('xorrisofs', '', 'directory', 'directory'),
                ('xorrisofs', '', 'directory', 'tracks'),
                ('', 'mkudffs', 'directory', 'directory'),
                ('', 'mkudffs', 'directory', 'tracks'),
                ('xorrisofs', 'mkudffs', 'directory', 'directory'),
                ('xorrisofs', 'mkudffs', 'directory', 'tracks'),
                ('xorrisofs', '', 'iso', 'iso'),
                ('xorrisofs', 'mkudffs', 'iso', 'iso'),
                ('xorrisofs', 'mkudffs', 'udf', 'udf'),
                ('', 'mkudffs', 'udf', 'udf'),
            ],
            # Video ripper
            'video_ripper': (
                [ ('', Config.defaultVideoRipper()) ] +
                [ (Ripper, Ripper) for Ripper in Config.videoRippers() ]
            ),
            # Video archive
            'video_archive_tv_subpath': [
                ('', str(Config.defaultTVArchiveSubpath())),
                (str(Config.defaultTVArchiveSubpath()),
                 str(Config.defaultTVArchiveSubpath()))
            ],
            'video_archive_movie_subpath': [
                ('', str(Config.defaultMovieArchiveSubpath())),
                (str(Config.defaultMovieArchiveSubpath()),
                 str(Config.defaultMovieArchiveSubpath()))
            ],
            # Video transcoder
            'video_transcoder': (
                [ ('', Config.defaultVideoTranscoder()) ] +
                [ (Coder, Coder) for Coder in Config.videoTranscoders() ]
            ),
            # Video transcode subpath
            'tv_transcode_subpath': [
                ('', str(Config.defaultTVTranscodeSubpath())),
                (str(Config.defaultTVTranscodeSubpath()),
                 str(Config.defaultTVTranscodeSubpath()))
            ],
            'movie_transcode_subpath': [
                ('', str(Config.defaultMovieTranscodeSubpath())),
                (str(Config.defaultMovieTranscodeSubpath()),
                 str(Config.defaultMovieTranscodeSubpath()))
            ],
            # Video tagger
            'video_tagger': (
                [
                    ('', Config.getDefaultVideoTagger(
                        Config.defaultVideoTranscoder())
                     )
                ] +
                [ (Tagger, Tagger) for Tagger in Config.videoTaggers() ]
            ),
        }
    )
)
def test_config_gen(
        fs,
        monkeypatch,
        InputSequenceFactory,
        PatchedWhichFactory,
        MusicbrainzUser, MusicbrainzPasswordCmd,
        ExpectedMusicbrainzUser, ExpectedMusicbrainzPasswordCmd,
        ConfigSubpath, ExpectedConfigSubpath,
        AudioQuality, ExpectedAudioQuality,
        AudioArchiver, ExpectedAudioArchiver,
        AudioArchiveTranscoder, ExpectedAudioArchiveTranscoder,
        AudioRipper, ExpectedAudioRipper,
        AudioRipperDelay, ExpectedAudioRipperDelay,
        AudioRipperArgs, ExpectedAudioRipperArgs,
        AudioArchiveSubpath, ExpectedAudioArchiveSubpath,
        AudioTranscoder, ExpectedAudioTranscoder,
        AudioTranscodeSubpath, ExpectedAudioTranscodeSubpath,
        AudioTagger, ExpectedAudioTagger,
        VideoQuality, ExpectedVideoQuality,
        VideoArchiver, ExpectedVideoArchiver,
        VideoArchiveTranscoder, ExpectedVideoArchiveTranscoder,
        Xorrisofs, Mkudffs, VideoArchiveMode, VideoRipMode,
        VideoRipper, ExpectedVideoRipper,
        TVArchiveSubpath, ExpectedTVArchiveSubpath,
        MovieArchiveSubpath, ExpectedMovieArchiveSubpath,
        VideoTranscoder, ExpectedVideoTranscoder,
        TVTranscodeSubpath, ExpectedTVTranscodeSubpath,
        MovieTranscodeSubpath, ExpectedMovieTranscodeSubpath,
        VideoTagger, ExpectedVideoTagger,
):
    Excludes = []

    if not Xorrisofs:
        print('Disabling find of xorrisofs')
        Excludes.append('xorrisofs')
        Excludes.append('/sbin/xorrisofs')

    if not Mkudffs:
        print('Disabling find of mkudffs')
        Excludes.append('mkudffs')
        Excludes.append('/sbin/mkudffs')

    PatchedWhichFactory(Path.home(), *Excludes)

    print(
        f'Xorrisofs: {Xorrisofs} Mkudffs: {Mkudffs} VideoArchiveMode: '
        f'{VideoArchiveMode} VideoRipper: {VideoRipper} VideoRipMode: '
        f'{VideoRipMode}'
    )

    with monkeypatch.context() as M:
    # Force the config to not exist.
        M.setattr('pathlib.Path.exists', lambda _: False)

        BaseOutputDir = Path.home() / 'base'
        BaseOutputDir.mkdir(parents=True)

        def defaultInputOrPath(
                Subpath: str
        ) -> str:
            return ('' if Subpath == ''
                    else str(BaseOutputDir / Subpath))

        # Create an input sequence.

        # No password prompt if no user given.
        MusicbrainzInput = [
            MusicbrainzUser, MusicbrainzPasswordCmd
        ] if len(MusicbrainzUser) > 0 else [ MusicbrainzUser ]

        if len(MusicbrainzInput) > 1 and len(MusicbrainzPasswordCmd) > 0:
        # Prompts a second time if the password command is ill-formed.
            try:
                PassCmdList = ast.literal_eval(MusicbrainzPasswordCmd)
                if (not isinstance(PassCmdList, list) or
                    not all(isinstance(Elem, str) for Elem in PassCmdList)):
                    if len(MusicbrainzInput[0]) > 0:
                        MusicbrainzInput += [
                            '["pass", "musicbrainz.org/password"]'
                        ]
            except:
                if len(MusicbrainzInput[0]) > 0:
                    MusicbrainzInput += [
                        '["pass", "musicbrainz.org/password"]'
                    ]

        VideoArchiveModeInput = []

        ExpectedVideoArchiveMode = VideoArchiveMode

        # NOTE: This works for archive command not found, since 0 is the
        # default value (directory).
        match ExpectedVideoArchiver:
            case 'makemkvcon':
                match VideoArchiveMode:
                    case 'directory':
                        ModeInput = '0'
                    case 'iso':
                        assert Xorrisofs
                        ModeInput = '1'
                    case 'udf':
                        assert Mkudffs
                        ModeInput = '2' if Xorrisofs else '1'
                    case '':
                        ModeInput = ''
                        if Xorrisofs:
                            ExpectedVideoArchiveMode = 'iso'
                        elif Mkudffs:
                            ExpectedVideoArchiveMode = 'udf'
                        else:
                            ExpectedVideoArchiveMode = 'directory'
                    case _:
                        raise RuntimeError(
                            f'Unsupported video archive mode {VideoArchiveMode}'
                        )
            case 'dd':
                match VideoArchiveMode:
                    case 'iso':
                        assert Xorrisofs
                        ModeInput = '0'
                    case 'udf':
                        # We don't need mkudffs to create a UDF because that's
                        # the image dd will copy.
                        ModeInput = '1' if Xorrisofs else '0'
                    case '':
                        ModeInput = ''
                        if Xorrisofs:
                            ExpectedVideoArchiveMode = 'iso'
                        else:
                            ExpectedVideoArchiveMode = 'udf'
                    case _:
                        raise RuntimeError(
                            f'Unsupported video archive mode {VideoArchiveMode}'
                        )
            case _:
                raise RuntimeError(
                    f'Unsupported video archiver {VideoArchiver}'
                )

        VideoArchiveModeInput.append(ModeInput)

        VideoRipModeInput = []

        ExpectedVideoRipMode = VideoRipMode

        # NOTE: This works for rip command not found, since 0 is the
        # default value (directory).
        match ExpectedVideoRipper:
            case 'makemkvcon':
                match VideoRipMode:
                    case 'directory':
                        VideoRipModeInput.append('0')
                    case 'tracks':
                        VideoRipModeInput.append('1')
                    case 'iso':
                        assert Xorrisofs
                        VideoRipModeInput.append('2')
                    case 'udf':
                        assert Mkudffs
                        VideoRipModeInput.append('3' if Xorrisofs else '2')
                    case '':
                        VideoRipModeInput.append('')
                        ExpectedVideoRipMode = 'tracks'
                    case _:
                        raise RuntimeError(
                            f'Unsupported video rip mode {VideoRipMode}'
                        )
            case 'dd':
                match VideoRipMode:
                    case 'iso':
                        VideoRipModeInput.append('0')
                    case 'udf':
                        VideoRipModeInput.append('1' if Xorrisofs else '0')
                    case '':
                        VideoRipModeInput.append('')
                        if Xorrisofs:
                            ExpectedVideoRipMode = 'iso'
                        else:
                            ExpectedVideoRipMode = 'udf'
                    case _:
                        raise RuntimeError(
                            f'Unsupported video rip mode {VideoRipMode}'
                        )
            case 'ln':
                ExpectedVideoRipMode = ExpectedVideoArchiveMode
            case _:
                raise RuntimeError(
                    f'Unsupported video ripper {VideoRipper}'
                )


        Input = InputSequenceFactory(
            [
                'y',                # Say that we want to create a config.
                getValueKey(
                    ConfigSubpath,
                    [ str(P) for P in Config.userConfigSearchSubpaths() ]
                )
            ] + MusicbrainzInput +
            [
                str(BaseOutputDir), # Specify base directory.
                getValueKey(AudioArchiver, Config.audioArchivers()),
                getValueKey(AudioArchiveTranscoder,
                            Config.audioArchiveTranscoders()),
                defaultInputOrPath(AudioArchiveSubpath),
                getValueKey(AudioRipper, Config.audioRippers()),
                AudioRipperDelay,
                AudioRipperArgs,
                getValueKey(AudioTranscoder, Config.audioTranscoders()),
                getValueKey(AudioQuality, Config.qualities()),
                defaultInputOrPath(AudioTranscodeSubpath),
                getValueKey(AudioTagger, Config.audioTaggers()),
                getValueKey(VideoArchiver, Config.videoArchivers()),
                getValueKey(VideoArchiveTranscoder,
                            Config.videoArchiveTranscoders()),
                defaultInputOrPath(TVArchiveSubpath),
                defaultInputOrPath(MovieArchiveSubpath),
            ] + VideoArchiveModeInput +
            [
                getValueKey(VideoRipper, Config.videoRippers()),

            ] + VideoRipModeInput +
            [
                getValueKey(VideoTranscoder, Config.videoTranscoders()),
                getValueKey(VideoQuality, Config.qualities()),
                defaultInputOrPath(TVTranscodeSubpath),
                defaultInputOrPath(MovieTranscodeSubpath),
                getValueKey(VideoTagger, Config.videoTaggers()),
            ]
        )

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        def defaultExpectedOrPath(Subpath: str, DefaultSubpath: str):
            return (str(BaseOutputDir / DefaultSubpath) if Subpath == ''
                    else str(BaseOutputDir / Subpath))

        Expected = {
            'musicbrainz': {
                'user': ExpectedMusicbrainzUser,
                'password_cmd': ExpectedMusicbrainzPasswordCmd,
            },
            'base_output_dir': str(BaseOutputDir),
            'audio': {
                'archiver': str(sh.which(ExpectedAudioArchiver)).strip(),
                'archive_transcoder': str(
                    sh.which(ExpectedAudioArchiveTranscoder)
                ).strip(),
                'archive_output_dir': str(BaseOutputDir / ExpectedAudioArchiveSubpath),
                'ripper': str(sh.which(ExpectedAudioRipper)).strip(),
                'ripper_delay': ExpectedAudioRipperDelay,
                'ripper_args': ExpectedAudioRipperArgs,
                'transcoder': str(sh.which(ExpectedAudioTranscoder)).strip(),
                'quality': ExpectedAudioQuality,
                'transcode_output_dir': str(BaseOutputDir / ExpectedAudioTranscodeSubpath),
                'tagger': str(sh.which(ExpectedAudioTagger)).strip(),
            },
            'video': {
                'archiver': str(sh.which(ExpectedVideoArchiver)).strip(),
                'archive_transcoder': str(
                    sh.which(ExpectedVideoArchiveTranscoder)
                ).strip(),
                'tv': {
                    'archive_output_dir': str(BaseOutputDir / ExpectedTVArchiveSubpath),
                    'transcode_output_dir': str(BaseOutputDir / ExpectedTVTranscodeSubpath),
                },
                'movie': {
                    'archive_output_dir': str(BaseOutputDir / ExpectedMovieArchiveSubpath),
                    'transcode_output_dir': str(BaseOutputDir / ExpectedMovieTranscodeSubpath),
                },
                'archive_mode': ExpectedVideoArchiveMode,
                'ripper': str(sh.which(ExpectedVideoRipper)).strip(),
                'rip_mode': ExpectedVideoRipMode,
                'transcoder': str(sh.which(ExpectedVideoTranscoder)).strip(),
                'quality': ExpectedVideoQuality,
                'tagger': '',
            },
        }

        if Xorrisofs:
            Expected['video']['xorrisofs'] = str(sh.which('xorrisofs')).strip()

        if Mkudffs:
            Expected['video']['mkudffs'] = str(sh.which('mkudffs')).strip()

        ConfigPath = Path.home() / ExpectedConfigSubpath

        conf = Config()

        with open(ConfigPath, 'rb') as ConfigFile:
            ConfigDict = tomllib.load(ConfigFile)

        assert ConfigDict == Expected


def test_config_dict(
        fs,
        monkeypatch,
        ConfigFactory,
):

    ConfigDict = {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/password"],
        },
        'base_output_dir': '/home/me',
        'audio': {
            'quality': 'High',
            'archiver': '/usr/bin/cdparanoia',
            'archive_transcoder': '/usr/bin/flac',
            'archive_output_dir': '/home/me/archive/audio',
            'ripper': '/usr/bin/cdparanoia',
            'ripper_delay': '5',
            'ripper_args': ['-o','10'],
            'transcoder': '/usr/bin/flac',
            'transcode_output_dir': '/home/me/music',
            'tagger': '/usr/bin/metaflac',
        },
        'video': {
            'quality': 'Low',
            'archiver': '/usr/bin/dd',
            'archive_transcoder': '/usr/bin/cp',
            'tv': {
                'archive_output_dir': '/home/me/archive/video/tv',
                'transcode_output_dir': '/home/me/video/tv',
            },
            'movie': {
                'archive_output_dir': '/home/me/archive/video/movies',
                'transcode_output_dir': '/home/me/video/movies',
            },
            'archive_mode': 'udf',
            'ripper': '/usr/bin/makemkvcon',
            'transcoder': '/usr/bin/ln',
            'tagger': '',
        }
    }

    NewConfig = ConfigFactory(ConfigDict)

    assert NewConfig._items == ConfigDict

    DictStack = [ (ConfigDict, NewConfig) ]

    while DictStack:
        Dict, NewDict = DictStack.pop()
        assert Dict.keys() == NewDict.keys()
        assert Dict.items() == NewDict.items()
        for K in Dict.keys():
            if isinstance(Dict[K], dict):
                DictStack.append((Dict[K], NewDict[K]))
                continue
            assert NewDict[K] == Dict[K]


def test_write(
        fs,
        monkeypatch,
        DefaultConfig,
):
    ExpectedConfigDict = DefaultConfig._items

    with monkeypatch.context() as M:
        ConfigPath = Path.home() / DefaultConfig.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        DefaultConfig.write(ConfigPath)

        with open(ConfigPath, 'rb') as ConfigFile:
            ConfigDict = tomllib.load(ConfigFile)

        assert ConfigDict == ExpectedConfigDict


def test_api(
        fs,
        monkeypatch,
        DefaultConfig,
):
    ExpectedAudioArchiverType = Path(
        DefaultConfig._items['audio']['archiver']
    ).name
    ExpectedAudioArchiveTranscoderType = Path(
        DefaultConfig._items['audio']['archive_transcoder']
    ).name
    ExpectedAudioRipperType = Path(DefaultConfig._items['audio']['ripper']).name
    ExpectedAudioRipperCommand = DefaultConfig._items['audio']['ripper']
    ExpectedAudioRipperDelay = int(
        DefaultConfig._items['audio']['ripper_delay']
    )
    ExpectedAudioRipperArgs = DefaultConfig._items['audio']['ripper_args']
    ExpectedAudioTranscoderType = (
        Path(DefaultConfig._items['audio']['transcoder']).name
    )
    ExpectedAudioTranscoderCommand = DefaultConfig._items['audio']['transcoder']
    ExpectedAudioTaggerType = (
        Path(DefaultConfig._items['audio']['tagger']).name
    )
    ExpectedAudioTaggerCommand = DefaultConfig._items['audio']['tagger']
    ExpectedAudioArchiveDir = DefaultConfig._items['audio']['archive_output_dir']
    assert DefaultConfig.getAudioArchiverType() == ExpectedAudioArchiverType
    assert (
        DefaultConfig.getAudioArchiveTranscoderType() ==
        ExpectedAudioArchiveTranscoderType
    )
    assert DefaultConfig.getAudioRipperType() == ExpectedAudioRipperType
    assert DefaultConfig.getAudioRipperCommand() == ExpectedAudioRipperCommand
    assert DefaultConfig.getAudioRipperDelay() == ExpectedAudioRipperDelay
    assert DefaultConfig.getAudioRipperArgs() == ExpectedAudioRipperArgs
    assert DefaultConfig.getAudioTranscoderType() == ExpectedAudioTranscoderType
    assert DefaultConfig.getAudioTranscoderCommand() == ExpectedAudioTranscoderCommand
    assert DefaultConfig.getAudioArchiveDir() == ExpectedAudioArchiveDir
    assert DefaultConfig.getAudioTaggerType() == ExpectedAudioTaggerType
    assert DefaultConfig.getAudioTaggerCommand() == ExpectedAudioTaggerCommand

    ExpectedVideoArchiverType = Path(
        DefaultConfig._items['video']['archiver']
    ).name
    ExpectedVideoArchiveTranscoderType = Path(
        DefaultConfig._items['video']['archive_transcoder']
    ).name
    ExpectedVideoArchiverCommand = DefaultConfig._items['video']['archiver']
    ExpectedVideoArchiveMode = 'directory'
    ExpectedVideoRipperType = Path(DefaultConfig._items['video']['ripper']).name
    ExpectedVideoRipperCommand = DefaultConfig._items['video']['ripper']
    ExpectedVideoTranscoderType = (
        Path(DefaultConfig._items['video']['transcoder']).name
    )
    ExpectedVideoTranscoderCommand = DefaultConfig._items['video']['transcoder']
    ExpectedVideoTaggerType = (
        Path(DefaultConfig._items['video']['tagger']).name
    )
    ExpectedVideoTaggerCommand = DefaultConfig._items['video']['tagger']
    ExpectedTVArchiveDir = DefaultConfig._items['video']['tv']['archive_output_dir']
    ExpectedMovieArchiveDir = DefaultConfig._items['video']['movie']['archive_output_dir']
    ExpectedVideoTaggerType = (
        Path(DefaultConfig._items['video']['tagger']).name
    )
    ExpectedVideoTaggerCommand = DefaultConfig._items['video']['tagger']
    ExpectedTVTranscodeDir = DefaultConfig._items['video']['tv']['transcode_output_dir']
    ExpectedMovieTranscodeDir = DefaultConfig._items['video']['movie']['transcode_output_dir']
    assert DefaultConfig.getVideoArchiverType() == ExpectedVideoArchiverType
    assert (
        DefaultConfig.getVideoArchiveTranscoderType() ==
        ExpectedVideoArchiveTranscoderType
    )
    assert DefaultConfig.getVideoArchiverCommand() == ExpectedVideoArchiverCommand
    assert DefaultConfig.getVideoArchiveMode() == ExpectedVideoArchiveMode
    assert DefaultConfig.getVideoRipperType() == ExpectedVideoRipperType
    assert DefaultConfig.getVideoRipperCommand() == ExpectedVideoRipperCommand
    assert DefaultConfig.getVideoTranscoderType() == ExpectedVideoTranscoderType
    assert DefaultConfig.getVideoTranscoderCommand() == ExpectedVideoTranscoderCommand
    assert DefaultConfig.getVideoTaggerType() == ExpectedVideoTaggerType
    assert DefaultConfig.getVideoTaggerCommand() == ExpectedVideoTaggerCommand
    assert DefaultConfig.getTVArchiveDir() == ExpectedTVArchiveDir
    assert DefaultConfig.getMovieArchiveDir() == ExpectedMovieArchiveDir
    assert DefaultConfig.getVideoTaggerType() == ExpectedVideoTaggerType
    assert DefaultConfig.getVideoTaggerCommand() == ExpectedVideoTaggerCommand
    assert DefaultConfig.getTVTranscodeDir() == ExpectedTVTranscodeDir
    assert DefaultConfig.getMovieTranscodeDir() == ExpectedMovieTranscodeDir


def test_reconfig(
        fs,
        monkeypatch,
        ConfigFactory,
        ConfigDict,
        InputSequenceFactory,
        ConfigInputSequence,
        PatchedWhichFactory,
):
    NewConfigDict = copy.deepcopy(ConfigDict)
    NewConfigDict['audio']['quality'] = 'Low'
    NewConfigDict['audio']['ripper_delay'] = '5'
    NewConfigDict['audio']['ripper_args'] = ['-o', '20']
    NewConfigDict['video']['quality'] = 'High'
    NewConfigDict['video']['xorrisofs'] = '/usr/bin/xorrisofs'
    NewConfigDict['video']['mkudffs'] = '/usr/bin/mkudffs'
    NewConfigDict['video']['rip_mode'] = 'iso'

    PatchedWhichFactory(Path('/usr'))

    with monkeypatch.context() as M:
        NewConfig = ConfigFactory(ConfigDict)

        assert NewConfig._items == ConfigDict

        ConfigPath = Path.home() / Config.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        NewConfig.write(ConfigPath)

        ConfigInputSequence[19] = '2'  # iso video rip mode

        Input = InputSequenceFactory(ConfigInputSequence)

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        NewConfig.reconfig()

    assert NewConfig._items == NewConfigDict


def test_partial_config_gen(
        fs,
        monkeypatch,
        InputSequenceFactory,
):
    with monkeypatch.context() as M:
    # Force the config to not exist.
        M.setattr('pathlib.Path.exists', lambda _: False)

        class MockStdOut:
            def decode(self, kind, cmd) -> str:
                return ''

            def __getitem__(self, val) -> str:
                return self

            def __len__(self):
                return 0

        # Find all tools except a video ripper or transcoder, causing us to skip
        # configuring video settings.
        BadTools = ['makemkvcon', 'HandbrakeCLI', 'cp', 'ln', 'dd']
        BadTools += [Alt for Alt in map(lambda Tool: f'/sbin/{Tool}', BadTools)]
        def which(Tool: str):
            if not Tool or Tool in BadTools:
                raise sh.ErrorReturnCode_1(Tool, MockStdOut(), MockStdOut())
            return Path.home() / 'bin' / Tool

        M.setattr('sh.which', which)

        BaseOutputDir = Path.home() / 'base'
        BaseOutputDir.mkdir(parents=True)

        # Create an input sequence.

        Input = InputSequenceFactory(
            [
                'y',                # Say that we want to create a config.
                '',                 # Default config path
                'dartt',            # Musicbrainz user
                '',                 # Default password
                str(BaseOutputDir), # Specify base directory.
                '',                 # Default audio archiver
                '',                 # Default audio archive transcoder
                '',                 # Default audio archive patch
                '',                 # Default audio ripper
                '',                 # Default audio ripper delay
                '',                 # Default audio ripper args
                '',                 # Default audio transcoder
                '',                 # Default audio quality
                '',                 # Default audio transcode path
                '',                 # Default audio tagger
            ]
        )

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        Expected = {
            'base_output_dir': str(BaseOutputDir),
            'musicbrainz': {
                'user': 'dartt',
                'password_cmd': ["pass", "musicbrainz.org/password"],
            },
            'audio': {
                'quality': Config.defaultQuality(),
                'archiver': str(sh.which(Config.defaultAudioArchiver())).strip(),
                'archive_transcoder': str(
                    sh.which(Config.defaultAudioArchiveTranscoder())
                ).strip(),
                'archive_output_dir': str(BaseOutputDir / Config.defaultAudioArchiveSubpath()),
                'ripper': str(sh.which(Config.defaultAudioRipper())).strip(),
                'ripper_delay': str(Config.defaultAudioRipperDelay()),
                'ripper_args': Config.defaultAudioRipperArgs(),
                'transcoder': str(sh.which(Config.defaultAudioTranscoder())).strip(),
                'transcode_output_dir': str(BaseOutputDir / Config.defaultAudioTranscodeSubpath()),
                'tagger': str(sh.which(Config.getDefaultAudioTagger(Config.defaultAudioTranscoder()))).strip(),
            },
            'video': {
                'quality': '',
                'archiver': '',
                'archive_transcoder': '',
                'tv': {
                    'archive_output_dir': '',
                    'transcode_output_dir': '',
                },
                'movie': {
                    'archive_output_dir': '',
                    'transcode_output_dir': '',
                },
                'ripper': '',
                'transcoder': '',
                'tagger': '',
                'tagger': '',
                'xorrisofs': str(sh.which('xorrisofs')).strip(),
                'mkudffs': str(sh.which('mkudffs')).strip(),
            }
        }

        ConfigPath = Path.home() / Config.defaultUserConfigSubpath()

        conf = Config()

        with open(ConfigPath, 'rb') as ConfigFile:
            ConfigDict = tomllib.load(ConfigFile)

        print(f'ConfigDict: {ConfigDict}')
        print(f'Expected: {Expected}')
        assert ConfigDict == Expected


def test_reconfig_bad_default(
        fs,
        monkeypatch,
        ConfigFactory,
        ConfigDict,
        InputSequenceFactory,
        ConfigInputSequence,
        PatchedWhichFactory,
):
    NewConfigDict = copy.deepcopy(ConfigDict)

    ConfigDict['audio']['archiver'] = '/usr/bin/cdparanoia\n'
    ConfigDict['audio']['ripper'] = '/usr/bin/cdparanoia\n'

    NewConfigDict['audio']['quality'] = 'Low'
    NewConfigDict['audio']['ripper_delay'] = '6'
    NewConfigDict['video']['quality'] = 'High'
    NewConfigDict['video']['xorrisofs'] = '/usr/bin/xorrisofs'
    NewConfigDict['video']['mkudffs'] = '/usr/bin/mkudffs'
    NewConfigDict['video']['rip_mode'] = 'iso'

    PatchedWhichFactory(Path('/usr'))

    with monkeypatch.context() as M:

        NewConfig = ConfigFactory(ConfigDict)

        assert NewConfig._items == ConfigDict

        ConfigPath = Path.home() / Config.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        NewConfig.write(ConfigPath)

        ConfigInputSequence[3] = '0'     # Default audio archiver
        ConfigInputSequence[6] = '0'     # Default audio ripper
        ConfigInputSequence[7] = '6'     # Audio ripper delay
        ConfigInputSequence[8] = '-o 10' # Audio ripper args
        ConfigInputSequence[19] = '2'    # iso video rip mode
        Input = InputSequenceFactory(ConfigInputSequence)

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        NewConfig.reconfig()

    assert NewConfig._items == NewConfigDict


def test_reconfig_bad_input(
        fs,
        monkeypatch,
        ConfigFactory,
        ConfigDict,
        InputSequenceFactory,
        PatchedWhichFactory,
):
    NewConfigDict = copy.deepcopy(ConfigDict)
    NewConfigDict['audio']['quality'] = 'Low'
    NewConfigDict['audio']['ripper_delay'] = '6'
    NewConfigDict['audio']['ripper_args'] = ['-o', '15']
    NewConfigDict['video']['quality'] = 'High'
    NewConfigDict['video']['xorrisofs'] = '/usr/bin/xorrisofs'
    NewConfigDict['video']['mkudffs'] = '/usr/bin/mkudffs'
    NewConfigDict['video']['rip_mode'] = 'iso'

    ConfigDict['audio']['ripper_delay'] = '2'
    ConfigDict['audio']['ripper_args'] = ['-o', '10']

    PatchedWhichFactory(Path('/usr'))

    with monkeypatch.context() as M:

        NewConfig = ConfigFactory(ConfigDict)

        assert NewConfig._items == ConfigDict

        ConfigPath = Path.home() / Config.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        NewConfig.write(ConfigPath)

        Input = InputSequenceFactory(
            [
                '',  # Default config path
                '',  # Default musicbrainz user
                '',  # Default base directory
                '4', # Bad audio archiver
                '0', # Default audio archiver
                '',  # Default audio archive transcoder
                '',  # Default audio archive path
                '4', # Bad audio ripper
                '0', # Default audio ripper
                'five', # Bad Audio ripper delay
                '-2',   # Bad Audio ripper delay
                '2.4',  # Audio ripper delay
                '6', # Audio ripper delay
                '-o 15', # Audio ripper args
                '',  # Default audio transcoder
                getValueKey('Low', Config.qualities()), # Audio quality
                '',  # Default audio transcode path
                '',  # Default audio tagger
                '',  # Default video archiver
                '',  # Default video archive transcoder
                '',  # Default video archive tv path
                '',  # Default video archive movie path
                '',  # Default video archive mode
                '',  # Default video ripper
                '2', # iso video rip mode
                '',  # Default video transcoder
                getValueKey('High', Config.qualities()), # Video quality
                '',  # Default video transcode tv path
                '',  # Default video transcode movie path
                # '',  # No ask about video tagger
            ]
        )

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        NewConfig.reconfig()

    assert NewConfig._items == NewConfigDict


def test_reconfig_missing_item(
        fs,
        monkeypatch,
        ConfigFactory,
        ConfigDict,
        InputSequenceFactory,
        ConfigInputSequence,
        PatchedWhichFactory,
):
    NewConfigDict = copy.deepcopy(ConfigDict)
    NewConfigDict['audio']['quality'] = 'Low'
    NewConfigDict['audio']['ripper_delay'] = '6'
    NewConfigDict['video']['quality'] = 'High'
    NewConfigDict['video']['xorrisofs'] = '/usr/bin/xorrisofs'
    NewConfigDict['video']['mkudffs'] = '/usr/bin/mkudffs'
    NewConfigDict['video']['rip_mode'] = 'iso'

    PatchedWhichFactory(Path('/usr'))

    with monkeypatch.context() as M:
        NewConfig = ConfigFactory(ConfigDict)

        assert NewConfig._items == ConfigDict

        ConfigPath = Path.home() / Config.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        NewConfig.write(ConfigPath)

        ConfigInputSequence[3] = '0'     # Default audio archiver
        ConfigInputSequence[6] = '0'     # Default audio ripper
        ConfigInputSequence[7] = '6'     # Audio ripper delay
        ConfigInputSequence[8] = '-o 10' # Audio ripper args
        ConfigInputSequence[19] = '2'    # iso video rip mode

        Input = InputSequenceFactory(ConfigInputSequence)

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        NewConfig.reconfig()

    assert NewConfig._items == NewConfigDict


@pytest.mark.parametrize(
    'Type,Key',
    [
        Tuple for Tuple in itertools.product(
            ['audio', 'video'],
            [
                'quality',
                'archiver',
                'archive_transcoder',
                'ripper',
                'transcoder',
                'tagger'
            ]
        )
    ] + [
        ('audio', 'ripper_delay'),
        ('audio', 'ripper_args'),
        ('audio', 'archive_output_dir'),
        ('audio', 'transcode_output_dir'),
        ('video', 'archive_mode'),
        ('video', 'rip_mode'),
        ('video', 'tv_archive_output_dir'),
        ('video', 'movie_archive_output_dir'),
        ('video', 'tv_transcode_output_dir'),
        ('video', 'movie_transcode_output_dir'),
        ('video', 'tv'),
        ('video', 'movie'),
        (None, 'base_output_dir'),
    ]
)
def test_reconfig_deleted_item(
        fs,
        monkeypatch,
        ConfigFactory,
        ConfigDict,
        InputSequenceFactory,
        ConfigInputSequence,
        PatchedWhichFactory,
        Type,
        Key,
):
    NewConfigDict = copy.deepcopy(ConfigDict)
    NewConfigDict['audio']['quality'] = 'Low'
    NewConfigDict['audio']['ripper_args'] = ['-o', '20']
    NewConfigDict['audio']['ripper_delay'] = '5'
    NewConfigDict['audio']['transcoder'] = (
        '/usr/bin/flac' if Type == 'audio' and Key == 'transcoder'
        else '/usr/bin/oggenc'
    )
    NewConfigDict['video']['quality'] = 'High'
    NewConfigDict['video']['xorrisofs'] = '/usr/bin/xorrisofs'
    NewConfigDict['video']['mkudffs'] = '/usr/bin/mkudffs'
    NewConfigDict['video']['rip_mode'] = 'iso'
    NewConfigDict['video']['transcoder'] = (
        '/usr/bin/cp' if Type == 'video' and Key == 'transcoder'
        else '/usr/bin/ln'
    )

    PatchedWhichFactory(Path('/usr'))

    if Type is None and Key == 'base_output_dir':
        BaseOutputDir = Path.home() / 'base'
        BaseOutputDir.mkdir(parents=True)
        ConfigInputSequence[2] = str(BaseOutputDir)
        NewConfigDict['base_output_dir'] = str(BaseOutputDir)

    with monkeypatch.context() as M:
        if Type:
            if Key.startswith('tv_'):
                Key = Key[3:]
                del ConfigDict[Type]['tv'][Key]
            elif Key.startswith('movie_'):
                Key = Key[6:]
                del ConfigDict[Type]['movie'][Key]
            else:
                del ConfigDict[Type][Key]
        else:
            del ConfigDict[Key]

        NewConfig = ConfigFactory(ConfigDict)

        assert NewConfig._items == ConfigDict

        ConfigPath = Path.home() / Config.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        NewConfig.write(ConfigPath)

        ConfigInputSequence[19] = '2'    # iso video rip mode

        Input = InputSequenceFactory(ConfigInputSequence)

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        NewConfig.reconfig()

    assert NewConfig._items == NewConfigDict


@pytest.mark.parametrize(
    'Type,Key',
    [
        Tuple for Tuple in itertools.product(
            ['video'],
            [
                'archive_output_dir',
                'transcode_output_dir',
            ]
        )
    ]
)
def test_reconfig_extra_item(
        fs,
        monkeypatch,
        ConfigFactory,
        ConfigDict,
        InputSequenceFactory,
        ConfigInputSequence,
        PatchedWhichFactory,
        Type,
        Key,
):
    NewConfigDict = copy.deepcopy(ConfigDict)
    NewConfigDict['audio']['quality'] = 'Low'
    NewConfigDict['audio']['ripper_args'] = ['-o', '20']
    NewConfigDict['audio']['ripper_delay'] = '5'
    NewConfigDict['audio']['transcoder'] = (
        '/usr/bin/flac' if Type == 'audio' and Key == 'transcoder'
        else '/usr/bin/oggenc'
    )
    NewConfigDict['video']['quality'] = 'High'
    NewConfigDict['video']['xorrisofs'] = '/usr/bin/xorrisofs'
    NewConfigDict['video']['mkudffs'] = '/usr/bin/mkudffs'
    NewConfigDict['video']['rip_mode'] = 'iso'
    NewConfigDict['video']['transcoder'] = (
        '/usr/bin/cp' if Type == 'video' and Key == 'transcoder'
        else '/usr/bin/ln'
    )

    PatchedWhichFactory(Path('/usr'))

    if Type is None and Key == 'base_output_dir':
        BaseOutputDir = Path.home() / 'base'
        BaseOutputDir.mkdir(parents=True)
        ConfigInputSequence[2] = str(BaseOutputDir)
        NewConfigDict['base_output_dir'] = str(BaseOutputDir)

    with monkeypatch.context() as M:
        ConfigDict[Type][Key] = 'value'

        NewConfig = ConfigFactory(ConfigDict)

        assert NewConfig._items == ConfigDict

        ConfigPath = Path.home() / Config.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        NewConfig.write(ConfigPath)

        ConfigInputSequence[19] = '2'    # iso video rip mode

        Input = InputSequenceFactory(ConfigInputSequence)

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        NewConfig.reconfig()

    assert NewConfig._items == NewConfigDict


@pytest.mark.parametrize(
    'DiscType, ArchiveMode, RipMode',
    [['cd', 'tracks', 'tracks']] +
    [
        Combo for Combo in itertools.product(
            ['bd'],
            ['iso', 'udf', 'directory'],
            ['iso', 'udf', 'directory', 'tracks']
        )
    ]
)
def test_rip_archive_mode(
        DiscType, ArchiveMode, RipMode, ToolConfig, DefaultCD, TVBD
):
    TestConfig = ToolConfig(
        {
            'audio': {
                'ripper': f'/usr/bin/cdparanoia',
                'archive_mode': 'tracks',
                'rip_mode': 'tracks',
            },
            'video': {
                'ripper': f'/usr/bin/makemkvcon',
                'archive_mode': ArchiveMode,
                'rip_mode': RipMode,
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )

    Disc = DefaultCD if DiscType == 'cd' else TVBD

    if DiscType == 'cd':
        ExpectedShouldArchiveDisc = False
        ExpectedShouldRipDisc = False
    else:
        match ArchiveMode:
            case 'iso' | 'udf' | 'directory':
                ExpectedShouldArchiveDisc = True
            case 'tracks':
                raise RuntimeError(
                    f'Unexpected tracks video archive mode {ArchiveMode}'
                )
            case _:
                raise RuntimeError(f'Unknown video archive mode {ArchiveMode}')

        match RipMode:
            case 'iso' | 'udf' | 'directory':
                ExpectedShouldRipDisc = True
            case 'tracks':
                ExpectedShouldRipDisc = False
            case _:
                raise RuntimeError(f'Unknown video archive mode {ArchiveMode}')

    assert TestConfig.shouldArchiveDisc(Disc) == ExpectedShouldArchiveDisc
    assert TestConfig.shouldRipDisc(Disc) == ExpectedShouldRipDisc
