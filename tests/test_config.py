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
from dartt.config import Config
from pathlib import Path
import pytest
import sh
import tomllib
from typing import Callable, List, Sequence

def config_gen_test_product(Values: List[List]) -> List[List]:
    # Each outer list is a list of values to be tested.  For each outer list,
    # iterate over its contents holding the other lists to their first element.
    # This is like a Cartesian product if each of the other lists not being
    # iterated were size one.

    NumLists = len(Values)

    OuterResult = []
    for Index in range(NumLists):
        for Value in Values[Index]:
            InnerResult = ()
            for OtherIndex in range(NumLists):
                if OtherIndex != Index:
                    print(f'Appending other inner: {Values[OtherIndex][0]}')
                    InnerResult += Values[OtherIndex][0]
                else:
                    print(f'Appending this inner: {Value}')
                    InnerResult += Value
            print(f'Appending outer: {InnerResult}')
            OuterResult.append(InnerResult)

    print(f'OuterResult: {OuterResult}')
    return OuterResult

@pytest.mark.parametrize(
    'MusicbrainzUser, MusicbrainzPasswordCmd, ExpectedMusicbrainzUser, '
    'ExpectedMusicbrainzPasswordCmd,'

    'ConfigSubpath, ExpectedConfigSubpath,'

    'AudioQuality, ExpectedAudioQuality,'

    'AudioArchiver, ExpectedAudioArchiver,'

    'AudioRipper, ExpectedAudioRipper,'

    'AudioRipperDelay, ExpectedAudioRipperDelay,'

    'AudioRipperArgs, ExpectedAudioRipperArgs,'

    'AudioArchiveSubpath, ExpectedAudioArchiveSubpath,'

    'AudioTranscoder, ExpectedAudioTranscoder,'

    'AudioTranscodeSubpath, ExpectedAudioTranscodeSubpath,'

    'AudioTagger, ExpectedAudioTagger,'

    'VideoQuality, ExpectedVideoQuality,'

    'VideoRipper, ExpectedVideoRipper,'

    'VideoArchiveSubpath, ExpectedVideoArchiveSubpath,'

    'VideoTranscoder, ExpectedVideoTranscoder,'

    'MovieTranscodeSubpath, ExpectedMovieTranscodeSubpath,'

    'TVTranscodeSubpath, ExpectedTVTranscodeSubpath',

    config_gen_test_product(
        [
            # Musicbrainz
            [ ('', '', '', ''),
              ('dartt', '', 'dartt', ["pass", "musicbrainz.org/password"]),
              ('dartt', '["otherpass", "mbpass"]', 'dartt', ["otherpass",
                                                             "mbpass"]),
              ('dartt', '["otherpass", {"test": "bogus"}, "mbpass"]', 'dartt',
               ["pass", "musicbrainz.org/password"]),
              ('dartt', 'not non-python code', 'dartt',
               ["pass", "musicbrainz.org/password"]) ],
            # Config subpath
            ([ ('', str(Config.defaultUserConfigSubpath())) ] +
             [ (str(P), str(P)) for P in Config.userConfigSearchSubpaths() ]),
            # Audio quality
            ([ ('', Config.defaultQuality()) ] +
             [ (Quality, Quality) for Quality in Config.qualities() ]),
            # Audio archiver
            ([ ('', Config.defaultAudioArchiver()) ] +
             [ (Archiver, Archiver) for Archiver in Config.audioArchivers() ]),
            # Audio ripper
            ([ ('', Config.defaultAudioRipper()) ] +
             [ (Ripper, Ripper) for Ripper in Config.audioRippers() ]),
            # Audio ripper delay
            ([ ('', Config.defaultAudioRipperDelay()) ] +
             [ (str(Config.defaultAudioRipperDelay()),
                str(Config.defaultAudioRipperDelay())) ]),
            # Audio ripper args
            ([ ('', []) ] +
             [ ('-o 10', ['-o', '10']) ]),
            # Audio archive
            [ ('', str(Config.defaultAudioArchiveSubpath())),
              (str(Config.defaultAudioArchiveSubpath()),
               str(Config.defaultAudioArchiveSubpath())) ],
            # Audio transcoder
            ([ ('', Config.defaultAudioTranscoder()) ] +
             [ (Coder, Coder) for Coder in Config.audioTranscoders() ]),
            # Audio transcode subpath
            [ ('', str(Config.defaultAudioTranscodeSubpath())),
              (str(Config.defaultAudioTranscodeSubpath()),
               str(Config.defaultAudioTranscodeSubpath())) ],
            # Audio tagger
            ([ ('', Config.getDefaultAudioTagger(Config.defaultAudioTranscoder())) ] +
             [ (Tagger, Tagger) for Tagger in Config.audioTaggers() ]),
            # Video quality
            ([ ('', Config.defaultQuality()) ] +
             [ (Quality, Quality) for Quality in Config.qualities() ]),
            # Video ripper
            ([ ('', Config.defaultVideoRipper()) ] +
             [ (Ripper, Ripper) for Ripper in Config.videoRippers() ]),
            # Video archive
            [ ('', str(Config.defaultVideoArchiveSubpath())),
              (str(Config.defaultVideoArchiveSubpath()),
               str(Config.defaultVideoArchiveSubpath())) ],
            # Video transcoder
            ([ ('', Config.defaultVideoTranscoder()) ] +
             [ (Coder, Coder) for Coder in Config.videoTranscoders() ]),
            # Movie transcode subpath
            [ ('', str(Config.defaultMovieTranscodeSubpath())),
              (str(Config.defaultMovieTranscodeSubpath()),
               str(Config.defaultMovieTranscodeSubpath()))],
            # TV transcode subpath
            [ ('', str(Config.defaultTVTranscodeSubpath())),
              (str(Config.defaultTVTranscodeSubpath()),
               str(Config.defaultTVTranscodeSubpath())) ]
        ]
    )
)
def test_config_gen(
        tmp_path,
        monkeypatch,
        inputSequenceFactory,
        MusicbrainzUser, MusicbrainzPasswordCmd,
        ExpectedMusicbrainzUser, ExpectedMusicbrainzPasswordCmd,
        ConfigSubpath, ExpectedConfigSubpath,
        AudioQuality, ExpectedAudioQuality,
        AudioArchiver, ExpectedAudioArchiver,
        AudioRipper, ExpectedAudioRipper,
        AudioRipperDelay, ExpectedAudioRipperDelay,
        AudioRipperArgs, ExpectedAudioRipperArgs,
        AudioArchiveSubpath, ExpectedAudioArchiveSubpath,
        AudioTranscoder, ExpectedAudioTranscoder,
        AudioTranscodeSubpath, ExpectedAudioTranscodeSubpath,
        AudioTagger, ExpectedAudioTagger,
        VideoQuality, ExpectedVideoQuality,
        VideoRipper, ExpectedVideoRipper,
        VideoArchiveSubpath, ExpectedVideoArchiveSubpath,
        VideoTranscoder, ExpectedVideoTranscoder,
        MovieTranscodeSubpath, ExpectedMovieTranscodeSubpath,
        TVTranscodeSubpath, ExpectedTVTranscodeSubpath
):
    with monkeypatch.context() as M:
        # Force the config to not exist.
        M.setattr('pathlib.Path.exists', lambda _: False)

        # Use a fake home directory.
        HomeDir = tmp_path / 'home'
        HomeDir.mkdir()
        M.setattr('pathlib.Path.home', lambda: HomeDir)

        # Find all tools.
        M.setattr('sh.which', lambda Tool: HomeDir / 'bin' / Tool)

        BaseOutputDir = HomeDir / 'base'
        BaseOutputDir.mkdir()

        def defaultInputOrPath(
                Subpath: str
        ) -> str:
            return ('' if Subpath == ''
                    else str(BaseOutputDir / Subpath))

        def getValueKey(
                Value: str,
                Seq: Sequence[str]
        ) -> str:
            Keys = [ f'{K}' for K,V in enumerate(Seq) if V == Value ]
            if Keys:
                return Keys[0]
            return ''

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

        Input = inputSequenceFactory(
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
                defaultInputOrPath(AudioArchiveSubpath),
                getValueKey(AudioRipper, Config.audioRippers()),
                AudioRipperDelay,
                AudioRipperArgs,
                getValueKey(AudioTranscoder, Config.audioTranscoders()),
                getValueKey(AudioQuality, Config.qualities()),
                defaultInputOrPath(AudioTranscodeSubpath),
                getValueKey(AudioTagger, Config.audioTaggers()),
                getValueKey(VideoRipper, Config.videoRippers()),
                defaultInputOrPath(VideoArchiveSubpath),
                getValueKey(VideoTranscoder, Config.videoTranscoders()),
                getValueKey(VideoQuality, Config.qualities()),
                defaultInputOrPath(MovieTranscodeSubpath),
                defaultInputOrPath(TVTranscodeSubpath)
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
                'ripper': str(sh.which(ExpectedVideoRipper)).strip(),
                'archive_output_dir': str(BaseOutputDir / ExpectedVideoArchiveSubpath),
                'transcoder': str(sh.which(ExpectedVideoTranscoder)).strip(),
                'quality': ExpectedVideoQuality,
                'movies': {
                    'transcode_output_dir': str(BaseOutputDir / ExpectedMovieTranscodeSubpath),
                },
                'tv': {
                    'transcode_output_dir': str(BaseOutputDir / ExpectedTVTranscodeSubpath),
                },
            },
        }

        ConfigPath = HomeDir / ExpectedConfigSubpath

        conf = Config()

        with open(ConfigPath, 'rb') as ConfigFile:
            ConfigDict = tomllib.load(ConfigFile)

        assert ConfigDict == Expected

def test_config_dict(
        tmp_path,
        monkeypatch,
        configFactory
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
            'ripper': '/usr/bin/makemkvcon',
            'transcoder': '/usr/bin/HandbrakeCLI',
            'archive_output_dir': '/home/me/archive/video',
            'tv': {
                'transcode_output_dir': '/home/me/movies',
            },
            'movies': {
                'transcode_output_dir': '/home/me/tv',
            }
        }
    }

    NewConfig = configFactory(ConfigDict)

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
        tmp_path,
        monkeypatch,
        configFactory
):
    Config = configFactory()

    ExpectedConfigDict = Config._items

    with monkeypatch.context() as M:
        # Use a fake home directory.  Config constructor should have created it.
        HomeDir = tmp_path / 'home'
        M.setattr('pathlib.Path.home', lambda: HomeDir)

        ConfigPath = HomeDir / Config.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        Config.write(ConfigPath)

        with open(ConfigPath, 'rb') as ConfigFile:
            ConfigDict = tomllib.load(ConfigFile)

        assert ConfigDict == ExpectedConfigDict

def test_api(
        tmp_path,
        monkeypatch,
        configFactory
):
    Config = configFactory()

    ExpectedAudioArchiverType = Path(Config._items['audio']['archiver']).name
    ExpectedAudioRipperType = Path(Config._items['audio']['ripper']).name
    ExpectedAudioRipperCommand = Config._items['audio']['ripper']
    ExpectedAudioRipperDelay = int(Config._items['audio']['ripper_delay'])
    ExpectedAudioRipperArgs = Config._items['audio']['ripper_args']
    ExpectedAudioTranscoderType = (
        Path(Config._items['audio']['transcoder']).name
    )
    ExpectedAudioTranscoderCommand = Config._items['audio']['transcoder']
    ExpectedAudioTaggerType = (
        Path(Config._items['audio']['tagger']).name
    )
    ExpectedAudioTaggerCommand = Config._items['audio']['tagger']
    ExpectedAudioArchiveDir = Config._items['audio']['archive_output_dir']
    assert Config.getAudioArchiverType() == ExpectedAudioArchiverType
    assert Config.getAudioRipperType() == ExpectedAudioRipperType
    assert Config.getAudioRipperCommand() == ExpectedAudioRipperCommand
    assert Config.getAudioRipperDelay() == ExpectedAudioRipperDelay
    assert Config.getAudioRipperArgs() == ExpectedAudioRipperArgs
    assert Config.getAudioTranscoderType() == ExpectedAudioTranscoderType
    assert Config.getAudioTranscoderCommand() == ExpectedAudioTranscoderCommand
    assert Config.getAudioArchiveDir() == ExpectedAudioArchiveDir
    assert Config.getAudioTaggerType() == ExpectedAudioTaggerType
    assert Config.getAudioTaggerCommand() == ExpectedAudioTaggerCommand

    ExpectedVideoRipperType = Path(Config._items['video']['ripper']).name
    ExpectedVideoRipperCommand = Config._items['video']['ripper']
    ExpectedVideoTranscoderType = (
        Path(Config._items['video']['transcoder']).name
    )
    ExpectedVideoTranscoderCommand = Config._items['video']['transcoder']
    ExpectedVideoArchiveDir = Config._items['video']['archive_output_dir']
    assert Config.getVideoRipperType() == ExpectedVideoRipperType
    assert Config.getVideoRipperCommand() == ExpectedVideoRipperCommand
    assert Config.getVideoTranscoderType() == ExpectedVideoTranscoderType
    assert Config.getVideoTranscoderCommand() == ExpectedVideoTranscoderCommand
    assert Config.getVideoArchiveDir() == ExpectedVideoArchiveDir

def test_reconfig(
        tmp_path,
        monkeypatch,
        configFactory,
        inputSequenceFactory
):
    ConfigDict = {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/dartt/password"],
        },
        'base_output_dir': '/home/me',
        'audio': {
            'quality': 'High',
            'archiver': '/usr/bin/cdparanoia',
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
            'ripper': '/usr/bin/makemkvcon',
            'transcoder': '/user/bin/HandbrakeCLI',
            'archive_output_dir': '/home/me/archive/video',
            'tv': {
                'transcode_output_dir': '/home/me/movies',
            },
            'movies': {
                'transcode_output_dir': '/home/me/tv',
            }
        }
    }

    NewConfigDict = {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/dartt/password"],
        },
        'base_output_dir': '/home/me',
        'audio': {
            'quality': 'Low',
            'archiver': '/usr/bin/cdparanoia',
            'archive_output_dir': '/home/me/archive/audio',
            'ripper': '/usr/bin/cdparanoia',
            'ripper_delay': '5',
            'ripper_args': ['-o', '20'],
            'transcoder': '/usr/bin/oggenc',
            'transcode_output_dir': '/home/me/music',
            'tagger': '/usr/bin/metaflac',
        },
        'video': {
            'quality': 'High',
            'ripper': '/usr/bin/makemkvcon',
            'transcoder': '/usr/bin/HandbrakeCLI',
            'archive_output_dir': '/home/me/archive/video',
            'tv': {
                'transcode_output_dir': '/home/me/movies',
            },
            'movies': {
                'transcode_output_dir': '/home/me/tv',
            }
        }
    }

    def getValueKey(
            Value: str,
            Seq: Sequence[str]
    ) -> str:
        Keys = [ f'{K}' for K,V in enumerate(Seq) if V == Value ]
        if Keys:
            return Keys[0]
        return ''

    with monkeypatch.context() as M:
        # Use a fake home directory.
        HomeDir = tmp_path / 'home'

        M.setattr('pathlib.Path.home', lambda: HomeDir)

        NewConfig = configFactory(ConfigDict)

        assert NewConfig._items == ConfigDict

        ConfigPath = HomeDir / Config.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        NewConfig.write(ConfigPath)

        Input = inputSequenceFactory(
            [
                '',  # Default config path
                '',  # Default musicbrainz user
                '',  # Default base directory
                '',  # Default archiver
                '',  # Default audio archive path
                '',  # Default ripper
                '5', # Audio ripper delay
                '-o 20', # Audio ripper args
                '',  # Default audio transcoder
                getValueKey('Low', Config.qualities()), # Audio quality
                '',  # Default audio transcode path
                '',  # Default audio tagger
                '',  # Default video ripper
                '',  # Default video archive path
                '',  # Default video transcoder
                getValueKey('High', Config.qualities()), # Video quality
                '',  # Default movie transcode path
                ''   # Default TV transcode path
            ]
        )

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        # Find all tools.
        M.setattr('sh.which',
                  lambda Tool: Path('/usr') / 'bin' / Tool)

        NewConfig.reconfig()

    assert NewConfig._items == NewConfigDict

def test_partial_config_gen(
        tmp_path,
        monkeypatch,
        inputSequenceFactory,
):
    with monkeypatch.context() as M:
        # Force the config to not exist.
        M.setattr('pathlib.Path.exists', lambda _: False)

        # Use a fake home directory.
        HomeDir = tmp_path / 'home'
        HomeDir.mkdir()
        M.setattr('pathlib.Path.home', lambda: HomeDir)

        class MockStdOut:
            def decode(self, kind, cmd) -> str:
                return ''

            def __getitem__(self, val) -> str:
                return self

            def __len__(self):
                return 0

        # Find all tools except a video ripper or transcoder, causing us to skip
        # configuring video settings.
        def which(Tool: str):
            if Tool == 'makemkvcon' or Tool == 'HandbrakeCLI':
                raise sh.ErrorReturnCode_1(Tool, MockStdOut(), MockStdOut())
            return HomeDir / 'bin' / Tool

        M.setattr('sh.which', which)

        BaseOutputDir = HomeDir / 'base'
        BaseOutputDir.mkdir()

        # Create an input sequence.

        Input = inputSequenceFactory(
            [
                'y',                # Say that we want to create a config.
                '',                 # Default config path
                'dartt',            # Musicbrainz user
                '',                 # Default password
                str(BaseOutputDir), # Specify base directory.
                '',                 # Default audio archiver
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
                'ripper': '',
                'archive_output_dir': '',
                'transcoder': '',
                'tv': {
                    'transcode_output_dir': ''
                },
                'movies': {
                    'transcode_output_dir': ''
                }
            }
        }

        ConfigPath = HomeDir / Config.defaultUserConfigSubpath()

        conf = Config()

        with open(ConfigPath, 'rb') as ConfigFile:
            ConfigDict = tomllib.load(ConfigFile)

        print(f'ConfigDict: {ConfigDict}')
        print(f'Expected: {Expected}')
        assert ConfigDict == Expected

def test_reconfig_bad_default(
        tmp_path,
        monkeypatch,
        configFactory,
        inputSequenceFactory
):
    ConfigDict = {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/dartt/password"],
        },
        'base_output_dir': '/home/me',
        'audio': {
            'quality': 'High',
            'archiver': '/usr/bin/cdparanoia\n',
            'archive_output_dir': '/home/me/archive/audio',
            'ripper': '/usr/bin/cdparanoia\n',
            'ripper_delay': '2',
            'ripper_args': ['-o', '5'],
            'transcoder': '/usr/bin/oggenc',
            'transcode_output_dir': '/home/me/music',
            'tagger': '/usr/bin/metaflac',
        },
        'video': {
            'quality': 'Low',
            'ripper': '/usr/bin/makemkvcon',
            'transcoder': '/user/bin/HandbrakeCLI',
            'archive_output_dir': '/home/me/archive/video',
            'tv': {
                'transcode_output_dir': '/home/me/movies',
            },
            'movies': {
                'transcode_output_dir': '/home/me/tv',
            }
        }
    }

    NewConfigDict = {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/dartt/password"],
        },
        'base_output_dir': '/home/me',
        'audio': {
            'quality': 'Low',
            'archiver': '/usr/bin/cdparanoia',
            'archive_output_dir': '/home/me/archive/audio',
            'ripper': '/usr/bin/cdparanoia',
            'ripper_delay': '6',
            'ripper_args': ['-o', '10'],
            'transcoder': '/usr/bin/oggenc',
            'transcode_output_dir': '/home/me/music',
            'tagger': '/usr/bin/metaflac',
        },
        'video': {
            'quality': 'High',
            'ripper': '/usr/bin/makemkvcon',
            'transcoder': '/usr/bin/HandbrakeCLI',
            'archive_output_dir': '/home/me/archive/video',
            'tv': {
                'transcode_output_dir': '/home/me/movies',
            },
            'movies': {
                'transcode_output_dir': '/home/me/tv',
            }
        }
    }

    def getValueKey(
            Value: str,
            Seq: Sequence[str]
    ) -> str:
        Keys = [ f'{K}' for K,V in enumerate(Seq) if V == Value ]
        if Keys:
            return Keys[0]
        return ''

    with monkeypatch.context() as M:
        # Use a fake home directory.
        HomeDir = tmp_path / 'home'

        M.setattr('pathlib.Path.home', lambda: HomeDir)

        NewConfig = configFactory(ConfigDict)

        assert NewConfig._items == ConfigDict

        ConfigPath = HomeDir / Config.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        NewConfig.write(ConfigPath)

        Input = inputSequenceFactory(
            [
                '',  # Default config path
                '',  # Default musicbrainz user
                '',  # Default base directory
                '0', # Default audio archiver
                '',  # Default audio archive path
                '0', # Default audio ripper
                '6', # Audio ripper delay
                '-o 10', # Audio ripper args
                '',  # Default audio transcoder
                getValueKey('Low', Config.qualities()), # Audio quality
                '',  # Default audio transcode path
                '',  # Default audio tagger
                '',  # Default video ripper
                '',  # Default video archive path
                '',  # Default video transcoder
                getValueKey('High', Config.qualities()), # Video quality
                '',  # Default movie transcode path
                ''   # Default TV transcode path
            ]
        )

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        # Find all tools.
        M.setattr('sh.which',
                  lambda Tool: Path('/usr') / 'bin' / Tool)

        NewConfig.reconfig()

    assert NewConfig._items == NewConfigDict


def test_reconfig_bad_input(
        tmp_path,
        monkeypatch,
        configFactory,
        inputSequenceFactory
):
    ConfigDict = {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/dartt/password"],
        },
        'base_output_dir': '/home/me',
        'audio': {
            'quality': 'High',
            'archiver': '/usr/bin/cdparanoia',
            'archive_output_dir': '/home/me/archive/audio',
            'ripper': '/usr/bin/cdparanoia',
            'ripper_delay': '2',
            'ripper_args': ['-o', '10'],
            'transcoder': '/usr/bin/oggenc',
            'transcode_output_dir': '/home/me/music',
            'tagger': '/usr/bin/metaflac',
        },
        'video': {
            'quality': 'Low',
            'ripper': '/usr/bin/makemkvcon',
            'transcoder': '/user/bin/HandbrakeCLI',
            'archive_output_dir': '/home/me/archive/video',
            'tv': {
                'transcode_output_dir': '/home/me/movies',
            },
            'movies': {
                'transcode_output_dir': '/home/me/tv',
            }
        }
    }

    NewConfigDict = {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/dartt/password"],
        },
        'base_output_dir': '/home/me',
        'audio': {
            'quality': 'Low',
            'archiver': '/usr/bin/cdparanoia',
            'archive_output_dir': '/home/me/archive/audio',
            'ripper': '/usr/bin/cdparanoia',
            'ripper_delay': '6',
            'ripper_args': ['-o', '15'],
            'transcoder': '/usr/bin/oggenc',
            'transcode_output_dir': '/home/me/music',
            'tagger': '/usr/bin/metaflac',
        },
        'video': {
            'quality': 'High',
            'ripper': '/usr/bin/makemkvcon',
            'transcoder': '/usr/bin/HandbrakeCLI',
            'archive_output_dir': '/home/me/archive/video',
            'tv': {
                'transcode_output_dir': '/home/me/movies',
            },
            'movies': {
                'transcode_output_dir': '/home/me/tv',
            }
        }
    }

    def getValueKey(
            Value: str,
            Seq: Sequence[str]
    ) -> str:
        Keys = [ f'{K}' for K,V in enumerate(Seq) if V == Value ]
        if Keys:
            return Keys[0]
        return ''

    with monkeypatch.context() as M:
        # Use a fake home directory.
        HomeDir = tmp_path / 'home'

        M.setattr('pathlib.Path.home', lambda: HomeDir)

        NewConfig = configFactory(ConfigDict)

        assert NewConfig._items == ConfigDict

        ConfigPath = HomeDir / Config.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        NewConfig.write(ConfigPath)

        Input = inputSequenceFactory(
            [
                '',  # Default config path
                '',  # Default musicbrainz user
                '',  # Default base directory
                '4', # Bad audio archiver
                '0', # Default audio archiver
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
                '',  # Default video ripper
                '',  # Default video archive path
                '',  # Default video transcoder
                getValueKey('High', Config.qualities()), # Video quality
                '',  # Default movie transcode path
                ''   # Default TV transcode path
            ]
        )

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        # Find all tools.
        M.setattr('sh.which',
                  lambda Tool: Path('/usr') / 'bin' / Tool)

        NewConfig.reconfig()

    assert NewConfig._items == NewConfigDict



def test_reconfig_missing_item(
        tmp_path,
        monkeypatch,
        configFactory,
        inputSequenceFactory
):
    ConfigDict = {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/dartt/password"],
        },
        'base_output_dir': '/home/me',
        'audio': {
            'quality': 'High',
            'archiver': '/usr/bin/cdparanoia',
            'archive_output_dir': '/home/me/archive/audio',
            'ripper': '/usr/bin/cdparanoia',
            'transcoder': '/usr/bin/oggenc',
            'transcode_output_dir': '/home/me/music',
            'tagger': '/usr/bin/metaflac',
        },
        'video': {
            'quality': 'Low',
            'ripper': '/usr/bin/makemkvcon',
            'transcoder': '/user/bin/HandbrakeCLI',
            'archive_output_dir': '/home/me/archive/video',
            'tv': {
                'transcode_output_dir': '/home/me/movies',
            },
            'movies': {
                'transcode_output_dir': '/home/me/tv',
            }
        }
    }

    NewConfigDict = {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/dartt/password"],
        },
        'base_output_dir': '/home/me',
        'audio': {
            'quality': 'Low',
            'archiver': '/usr/bin/cdparanoia',
            'archive_output_dir': '/home/me/archive/audio',
            'ripper': '/usr/bin/cdparanoia',
            'ripper_delay': '6',
            'ripper_args': ['-o', '10'],
            'transcoder': '/usr/bin/oggenc',
            'transcode_output_dir': '/home/me/music',
            'tagger': '/usr/bin/metaflac',
        },
        'video': {
            'quality': 'High',
            'ripper': '/usr/bin/makemkvcon',
            'transcoder': '/usr/bin/HandbrakeCLI',
            'archive_output_dir': '/home/me/archive/video',
            'tv': {
                'transcode_output_dir': '/home/me/movies',
            },
            'movies': {
                'transcode_output_dir': '/home/me/tv',
            }
        }
    }

    def getValueKey(
            Value: str,
            Seq: Sequence[str]
    ) -> str:
        Keys = [ f'{K}' for K,V in enumerate(Seq) if V == Value ]
        if Keys:
            return Keys[0]
        return ''

    with monkeypatch.context() as M:
        # Use a fake home directory.
        HomeDir = tmp_path / 'home'

        M.setattr('pathlib.Path.home', lambda: HomeDir)

        NewConfig = configFactory(ConfigDict)

        assert NewConfig._items == ConfigDict

        ConfigPath = HomeDir / Config.defaultUserConfigSubpath()

        ConfigPath.parent.mkdir(parents=True)

        NewConfig.write(ConfigPath)

        Input = inputSequenceFactory(
            [
                '',  # Default config path
                '',  # Default musicbrainz user
                '',  # Default base directory
                '0', # Default audio archiver
                '',  # Default audio archive path
                '0', # Default audio ripper
                '6', # Audio ripper delay
                '-o 10', # Audio ripper args
                '',  # Default audio transcoder
                getValueKey('Low', Config.qualities()), # Audio quality
                '',  # Default audio transcode path
                '',  # Default audio tagger
                '',  # Default video ripper
                '',  # Default video archive path
                '',  # Default video transcoder
                getValueKey('High', Config.qualities()), # Video quality
                '',  # Default movie transcode path
                ''   # Default TV transcode path
            ]
        )

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        # Find all tools.
        M.setattr('sh.which',
                  lambda Tool: Path('/usr') / 'bin' / Tool)

        NewConfig.reconfig()

    assert NewConfig._items == NewConfigDict
