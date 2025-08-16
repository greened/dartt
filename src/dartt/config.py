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
import logging
from pathlib import Path
import sh
import tomli_w
import tomllib

import dartt.utils as utils

"""Configuration for dartt"""

class Config:
    """Hold all config values from both config files and any command-line
    options.  Values are accessed with a dictionary-like interface.  This
    dictionary is described by a TOML config file.

    """

    @classmethod
    def userConfigSearchSubpaths(cls):
        """ Return the possible subpaths for user's config under $HOME.

        :param cls: The Config class
        :returns: The subpaths to search for the user's config

        """
        return [ Path('.config') / 'dartt' / 'config.toml',
                 Path('.dartt') / 'config.toml' ]

    @classmethod
    def defaultUserConfigSubpath(cls):
        """ Return the defaul subpath for user's config under $HOME.

        :param cls: The Config class
        :returns: The default subpath to search for the user's config

        """
        return cls.userConfigSearchSubpaths()[0]

    @classmethod
    def configSearchPaths(cls):
        """ Return all possible paths for config files.

        :param cls: The Config class
        :returns: All paths to search for configs

        """
        return ([ Path('/etc/dartt/config.toml') ] +
                [ Path.home() / subpath
                  for subpath in cls.userConfigSearchSubpaths()])

    @classmethod
    def qualities(cls):
        """ Return all transcoding qualities.

        :param cls: The Config class
        :returns: The supported transcoding qualities

        """
        return [ 'Very High', 'High', 'Medium', 'Low' ]

    @classmethod
    def defaultQuality(cls):
        """ Return the default transcoding quality.

        :param cls: The Config class
        :returns: The default transcoding quality

        """
        return 'Very High'

    @classmethod
    def audioArchivers(cls):
        """ Return all supported audio archivers.

        :param cls: The Config class
        :returns: Supported audio archivers

        """
        return [ 'cdparanoia' ]

    @classmethod
    def defaultAudioArchiver(cls):
        """ Return the default audio archiver.

        :param cls: The Config class
        :returns: The default audio archiver

        """
        return cls.audioArchivers()[0]

    @classmethod
    def audioArchiveTranscoders(cls):
        """ Return all supported audio transcoders for creating archives.

        :param cls: The Config class
        :returns: Supported audio transcoders

        """
        return [ 'flac', 'cp' ]

    @classmethod
    def defaultAudioArchiveTranscoder(cls):
        """ Return the default audio transcoder for creating archives.

        :param cls: The Config class
        :returns: The default audio transcoder

        """
        return cls.audioArchiveTranscoders()[0]

    @classmethod
    def audioRippers(cls):
        """ Return all supported audio rippers.

        :param cls: The Config class
        :returns: Supported audio rippers

        """
        return [ 'cdparanoia' ]

    @classmethod
    def defaultAudioRipper(cls):
        """ Return the default audio ripper.

        :param cls: The Config class
        :returns: The default audio ripper

        """
        return cls.audioRippers()[0]

    @classmethod
    def defaultAudioRipperDelay(cls):
        """ Return the default audio ripper delay.

        :param cls: The Config class
        :returns: The default audio ripper delay

        """
        return '0'

    @classmethod
    def defaultAudioRipperArgs(cls):
        """ Return the default audio ripper args.

        :param cls: The Config class
        :returns: The default audio ripper args

        """
        return []

    @classmethod
    def defaultAudioArchiveSubpath(cls):
        """ Return the default subpath under the base path for archived audio.

        :param cls: The Config class
        :returns: The default subpath for archived video

        """
        return Path('archive') / 'audio'

    @classmethod
    def audioTranscoders(cls):
        """ Return all supported audio transcoders.

        :param cls: The Config class
        :returns: Supported audio transcoders

        """
        return [ 'fdkaac', 'ffmpeg', 'flac', 'lame', 'mac', 'mpcenc', 'oggenc',
                 'twolame', 'tta', 'wavpack' ]

    @classmethod
    def defaultAudioTranscoder(cls):
        """ Return the default audio transcoder.

        :param cls: The Config class
        :returns: The default audio transcoder

        """
        return cls.audioTranscoders()[2]

    @classmethod
    def defaultAudioTranscodeSubpath(cls):
        """ Return the default subpath under the base path for transcoded audio.

        :param cls: The Config class
        :returns: The default subpath for transcoded audio

        """
        return Path('music')

    @classmethod
    def audioTaggers(cls):
        """ Return all supported audio taggers.

        :param cls: The Config class
        :returns: Supported audio taggers

        """
        return [ 'metaflac' ]

    @classmethod
    def getDefaultAudioTagger(cls, AudioTranscoder: str):
        """ Return the default audio tagger.

        :param cls: The Config class
        :param AudioTranscoder: The transcoder being used
        :returns: The default audio tagger for the given transcoder

        """
        Taggers = {
            'fdkaac': 'atomicparsley',
            'ffmpeg': 'eyeD3',
            'flac': 'metaflac',
            'lame': 'eyeD3',
            'mac': 'eyeD3',
            'mpcenc': 'exiftool',
            'oggenc': 'vorbiscomment',
            'twolame': 'eyeD3',
            'tta': '',
            'wavpack': '',
        }

        return Taggers[AudioTranscoder]

    @classmethod
    def videoArchivers(cls):
        """ Return all supported video archivers.

        :param cls: The Config class
        :returns: Supported audio archivers

        """
        return [ 'makemkvcon', 'dd' ]

    @classmethod
    def defaultVideoArchiver(cls):
        """ Return the default video archiver.

        :param cls: The Config class
        :returns: The default video archiver

        """
        return cls.videoArchivers()[0]

    @classmethod
    def videoArchiveTranscoders(cls):
        """ Return all supported video transcoders for creating archives.

        :param cls: The Config class
        :returns: Supported video transcoders for creating archives.

        """
        return [ 'cp', 'ln', 'HandbrakeCLI' ]

    @classmethod
    def defaultVideoArchiveTranscoder(cls):
        """ Return the default video transcoder for creating archives.

        :param cls: The Config class
        :returns: The default video transcoder for creating archives.

        """
        return cls.videoArchiveTranscoders()[0]

    @classmethod
    def videoRippers(cls):
        """ Return all supported video rippers.

        :param cls: The Config class
        :returns: Supported video rippers

        """
        return [ 'makemkvcon', 'dd' ]

    @classmethod
    def defaultVideoRipper(cls):
        """ Return the default video ripper.

        :param cls: The Config class
        :returns: The default video ripper

        """
        return cls.videoRippers()[0]

    @classmethod
    def defaultVideoArchiveSubpath(cls):
        """ Return the default subpath under the base path for archived video.

        :param cls: The Config class
        :returns: The default subpath for archived video

        """
        return Path('archive') / 'video'

    @classmethod
    def videoTranscoders(cls):
        """ Return all supported video transcoders.

        :param cls: The Config class
        :returns: Supported video transcoders

        """
        return [ 'cp', 'ln', 'HandbrakeCLI' ]

    @classmethod
    def defaultVideoTranscoder(cls):
        """ Return the default video transcoder.

        :param cls: The Config class
        :returns: The default video transcoder

        """
        return cls.videoTranscoders()[0]

    @classmethod
    def defaultVideoTranscodeSubpath(cls):
        """Return the default subpath under the base path for transcoded
        videos.

        :param cls: The Config class
        :returns: The default subpath for transcoded videos

        """
        return Path('video')

    @classmethod
    def videoTaggers(cls):
        """ Return all supported video taggers.

        :param cls: The Config class
        :returns: Supported video taggers

        """
        return [ '' ]

    @classmethod
    def getDefaultVideoTagger(cls, VideoTranscoder: str):
        """ Return the default video tagger.

        :param cls: The Config class
        :param AudioTranscoder: The transcoder being used
        :returns: The default audio tagger for the given transcoder

        """
        if not VideoTranscoder:
            return ''

        Taggers = {
            'cp': '',
            'ln': '',
        }

        return Taggers[VideoTranscoder]

    def __init__(self):
        """Construct a Config object.  This reads config items from a hierarchy
        of files, with later reads overwriting values from earlier reads.  The
        read order is:

        /etc/dartt/config.toml
        $HOME/.dartt/config.toml
        $HOME/.config/dartt/config.toml

        :returns: A Config object

        """

        self._items = dict()

        if not any(Config.exists() for Config in self.configSearchPaths()):
            if utils.yesno('No configuration found, create one'):
                self._update(self._create())

        for ConfigFile in self.configSearchPaths():
            if ConfigFile.exists():
                with open(ConfigFile, 'rb') as File:
                    self._items.update(tomllib.load(File))

    def write(self, Output: Path):
        with open(Output, 'wb') as ConfigFile:
            tomli_w.dump(self._items, ConfigFile)

    def reconfig(self):
        for Subpath in self.userConfigSearchSubpaths():
            ConfigFile =  Path.home() / Subpath
            if ConfigFile.exists():
                with open(ConfigFile, 'rb') as File:
                    self._update(ConfigFile)
                    return

        # No config file found.
        self._update(Path.home() / self.defaultUserConfigSubpath())

    def getAudioArchiverType(self) -> str:
        return Path(self._items['audio']['archiver']).name

    def getAudioArchiverCommand(self) -> str:
        return self._items['audio']['archiver']

    def getAudioArchiveTranscoderType(self) -> str:
        return Path(self._items['audio']['archive_transcoder']).name

    def getAudioArchiveTranscoderCommand(self) -> str:
        return self._items['audio']['archive_transcoder']

    def getAudioRipperType(self) -> str:
        return Path(self._items['audio']['ripper']).name

    def getAudioRipperCommand(self) -> str:
        return self._items['audio']['ripper']

    def getAudioRipperDelay(self) -> int:
        assert self._items['audio']['ripper_delay'].isdigit()
        return int(self._items['audio']['ripper_delay'])

    def getAudioRipperArgs(self) -> int:
        return self._items['audio']['ripper_args']

    def getAudioTranscoderType(self) -> str:
        return Path(self._items['audio']['transcoder']).name

    def getAudioTranscoderCommand(self) -> str:
        return self._items['audio']['transcoder']

    def getAudioTaggerType(self) -> str:
        return Path(self._items['audio']['tagger']).name

    def getAudioTaggerCommand(self) -> str:
        return self._items['audio']['tagger']

    def getAudioArchiveDir(self) -> str:
        return self._items['audio']['archive_output_dir']

    def getAudioTranscodeDir(self) -> str:
        return self._items['audio']['transcode_output_dir']

    def getVideoArchiverType(self) -> str:
        return Path(self._items['video']['archiver']).name

    def getVideoArchiverCommand(self) -> str:
        return self._items['video']['archiver']

    def getVideoArchiveMode(self) -> str:
        return self._items['video']['archive_mode']

    def getVideoArchiveTranscoderType(self) -> str:
        return Path(self._items['video']['archive_transcoder']).name

    def getVideoArchiveTranscoderCommand(self) -> str:
        return self._items['video']['archive_transcoder']

    def getXorrisofsCommand(self) -> str:
        return self._items['video']['xorrisofs']

    def getVideoRipperType(self) -> str:
        return Path(self._items['video']['ripper']).name

    def getVideoRipperCommand(self) -> str:
        return self._items['video']['ripper']

    def getVideoRipMode(self) -> str:
        return self._items['video']['rip_mode']

    def getVideoTranscoderType(self) -> str:
        return Path(self._items['video']['transcoder']).name

    def getVideoTranscoderCommand(self) -> str:
        return self._items['video']['transcoder']

    def getVideoTaggerType(self) -> str:
        if not self._items['video']['tagger']:
            return ''
        return Path(self._items['video']['tagger']).name

    def getVideoTaggerCommand(self) -> str:
        return self._items['video']['tagger']

    def getVideoArchiveDir(self) -> str:
        return self._items['video']['archive_output_dir']

    def getVideoTranscodeDir(self) -> str:
        return self._items['video']['transcode_output_dir']

    def _update(self, ConfigPath):
        """Update the config file in the user's home directory.

        :returns: Dictionary containing the updated config contents
        """

        MusicbrainzUser = utils.query(
            'Musicbrainz user name',
            self._items['musicbrainz']['user'] or 'NONE'
        )

        self._items['musicbrainz']['user'] = (
            MusicbrainzUser if MusicbrainzUser != 'NONE' else ''
        )

        if self._items['musicbrainz']['user']:
            PassCmd = ''
            PassCmdList = []
            while len(PassCmd) == 0:
                PassCmd = utils.query(
                    'Musicbrainz password command',
                    (str(self._items['musicbrainz']['password_cmd']) or
                     '["pass", "musicbrainz.org/password"]')

                )
                try:
                    PassCmdList = ast.literal_eval(PassCmd)
                except:
                    # Try again
                    PassCmd = ''
                else:
                    if (not PassCmdList or not isinstance(PassCmdList, list) or
                        not all(isinstance(Elem, str) for Elem in PassCmdList)):
                        # Try again.
                        PassCmd = ''

            self._items['musicbrainz']['password_cmd'] = PassCmdList

        def found(Command: str):
            try:
                sh.which(Command)
            except sh.ErrorReturnCode_1:
                return False
            return True

        BaseOutputDirectory = ''
        while not BaseOutputDirectory:
            BaseOutputDirectory = utils.query(
                'Base output directory',
                self._items['base_output_dir'] or ''
            )
        self._items['base_output_dir'] = BaseOutputDirectory

        AudioArchivers = [Archiver for Archiver in self.audioArchivers()
                          if found(Archiver)]
        if AudioArchivers:
            DefaultAudioArchiver = (self.defaultAudioArchiver()
                                    if self.defaultAudioArchiver()
                                    in AudioArchivers
                                    else AudioArchivers[0])
            self._items['audio']['archiver'] = str(sh.which(
                utils.menu(
                    'Default audio archiver',
                    AudioArchivers,
                    self.getAudioArchiverType() or DefaultAudioArchiver
                )[1]
            )).strip()

            AudioArchiveTranscoders = [
                Transcoder for Transcoder in self.audioArchiveTranscoders()
                if found(Transcoder)
            ]
            if AudioArchiveTranscoders:
                DefaultAudioArchiveTranscoder = (
                    self.defaultAudioArchiveTranscoder()
                    if self.defaultAudioArchiveTranscoder()
                    in AudioArchiveTranscoders
                    else AudioArchiveTranscoders[0])
                self._items['audio']['archive_transcoder'] = str(sh.which(
                    utils.menu(
                        'Default audio archive transcoder',
                        AudioArchiveTranscoders,
                        self.getAudioArchiveTranscoderType() or
                        DefaultAudioArchiveTranscoder
                    )[1]
                )).strip()

            DefaultAudioArchiveOutputDirectory = (
                self._items['base_output_dir'] /
                self.defaultAudioArchiveSubpath()
            )
            self._items['audio']['archive_output_dir'] = (
                utils.query(
                    'Archive directory',
                    (self._items['audio']['archive_output_dir'] or
                     str(DefaultAudioArchiveOutputDirectory))
                )
            )

        AudioRippers = [Audio for Audio in self.audioRippers() if found(Audio)]
        if AudioRippers:
            DefaultAudioRipper = (self.defaultAudioRipper()
                                  if self.defaultAudioRipper() in AudioRippers
                                  else AudioRippers[0])
            self._items['audio']['ripper'] = str(sh.which(
                utils.menu(
                    'Default audio ripper',
                    AudioRippers,
                    self.getAudioRipperType() or DefaultAudioRipper
                )[1]
            )).strip()

            self._items['audio']['ripper_delay'] = (
                str(utils.queryPositiveInt(
                    'Audio ripper delay (seconds)',
                    int(self._items['audio'].get(
                        'ripper_delay', self.defaultAudioRipperDelay()
                    ) or self.defaultAudioRipperDelay())
                ))
            )

            self._items['audio']['ripper_args'] = (
                utils.query(
                    'Extra ripper arguments',
                    ' '.join(self._items['audio'].get(
                        'ripper_args', self.defaultAudioRipperArgs()
                    )) + ' '  # Add space for non-empty default.  Otherwise
                              # query will not accept empty input.
                ).split()
            )

        AudioTranscoders = [Coder for Coder in self.audioTranscoders()
                            if found(Coder)]
        if AudioTranscoders:
            DefaultTranscoder = (self.defaultAudioTranscoder()
                                 if self.defaultAudioTranscoder()
                                 in AudioTranscoders
                                 else AudioTranscoders[0])
            self._items['audio']['transcoder'] = str(sh.which(
                utils.menu(
                    'Default audio transcoder',
                    AudioTranscoders,
                    self.getAudioTranscoderType() or DefaultTranscoder
                )[1]
            )).strip()

            self._items['audio']['quality'] = (
                utils.menu(
                    'Default audio quality',
                    self.qualities(),
                    self._items['audio']['quality'] or self.defaultQuality()
                )[1]
            )

            DefaultTranscodeDir = (Path(self._items['base_output_dir']) /
                                   self.defaultAudioTranscodeSubpath())
            self._items['audio']['transcode_output_dir'] = (
                utils.query(
                    'Default audio transcode directory',
                    (self._items['audio']['transcode_output_dir'] or
                     str(DefaultTranscodeDir))
                )
            )

        AudioTaggers = [Tagger for Tagger in self.audioTaggers()
                            if found(Tagger)]
        if AudioTaggers:
            DefaultTagger = self.getDefaultAudioTagger(self.getAudioTranscoderType())
            DefaultTagger = (DefaultTagger if DefaultTagger in AudioTaggers
                             else AudioTaggers[0])
            self._items['audio']['tagger'] = str(sh.which(
                utils.menu(
                    'Default audio tagger',
                    AudioTaggers,
                    self.getAudioTaggerType() or DefaultTagger
                )[1]
            )).strip()

        if found('xorrisofs'):
            self._items['video']['xorrisofs'] = str(
                sh.which('xorrisofs')
            ).strip()

        VideoArchivers = [Archiver for Archiver in self.videoArchivers()
                          if found(Archiver)]

        if VideoArchivers:
            DefaultVideoArchiver = (self.defaultVideoArchiver()
                                    if self.defaultVideoArchiver()
                                    in VideoArchivers
                                    else VideoArchivers[0])
            self._items['video']['archiver'] = str(sh.which(
                utils.menu(
                    'Default video archiver',
                    VideoArchivers,
                    self.getVideoArchiverType() or DefaultVideoArchiver
                )[1]
            )).strip()

            VideoArchiveTranscoders = [
                Transcoder for Transcoder in self.videoArchiveTranscoders()
                if found(Transcoder)
            ]

            if VideoArchiveTranscoders:
                DefaultVideoArchiveTranscoder = (
                    self.defaultVideoArchiveTranscoder()
                    if self.defaultVideoArchiveTranscoder()
                    in VideoArchiveTranscoders
                    else VideoArchiveTranscoders[0]
                )
                self._items['video']['archive_transcoder'] = str(sh.which(
                    utils.menu(
                        'Default video archive transcoder',
                        VideoArchiveTranscoders,
                        self.getVideoArchiveTranscoderType() or
                        DefaultVideoArchiveTranscoder
                    )[1]
                )).strip()

            DefaultVideoArchiveOutputDirectory = (
                self._items['base_output_dir'] /
                self.defaultVideoArchiveSubpath()
            )
            self._items['video']['archive_output_dir'] = (
                utils.query(
                    'Archive directory',
                    (self._items['video']['archive_output_dir'] or
                     str(DefaultVideoArchiveOutputDirectory))
                )
            )

            ArchiverIsDD = (
                'Yes' if Path(self._items['video']['archiver']).name == 'dd'
                else 'No'
            )
            if ArchiverIsDD == 'Yes':
                self._items['video']['archive_mode'] = 'isx'
            else:
                ArchiveModeChoices = ['directory']
                DefaultMode = 'directory'

                if self._items['video'].get('xorrisofs'):
                    ArchiveModeChoices.append('iso')
                    DefaultMode = 'iso'

                ArchiveModeIndex, ArchiveModeValue = utils.menu(
                    'Archive mode', Choices=ArchiveModeChoices, Default=DefaultMode
                )
                self._items['video']['archive_mode'] = ArchiveModeValue

        VideoRippers = [Video for Video in self.videoRippers() if found(Video)]
        if VideoRippers:
            DefaultVideoRipper = (self.defaultVideoRipper()
                                  if self.defaultVideoRipper() in VideoRippers
                                  else VideoRippers[0])
            self._items['video']['ripper'] = str(sh.which(
                utils.menu(
                    'Default video ripper',
                    VideoRippers,
                    self.getVideoRipperType() or DefaultVideoRipper
                )[1]
            )).strip()

            RipperIsDD = (
                'Yes' if Path(self._items['video']['ripper']).name == 'dd'
                else 'No'
            )

            if RipperIsDD == 'Yes':
                self._items['video']['rip_mode'] = 'isx'
            else:
                RipModeChoices = ['directory']
                DefaultMode = 'directory'

                if self._items['video'].get('xorrisofs'):
                    RipModeChoices.append('iso')
                    DefaultMode = 'iso'

                RipModeIndex, RipModeValue = utils.menu(
                    'Rip mode', Choices=RipModeChoices, Default=DefaultMode
                )
                self._items['video']['rip_mode'] = RipModeValue

        VideoTranscoders = [Coder for Coder in self.videoTranscoders()
                            if found(Coder)]
        if VideoTranscoders:
            DefaultTranscoder =  (self.defaultVideoTranscoder()
                                  if self.defaultVideoTranscoder() in
                                  VideoTranscoders else VideoTranscoders[0])
            self._items['video']['transcoder'] = str(sh.which(
                utils.menu(
                    'Default video transcoder',
                    VideoTranscoders,
                    self.getVideoTranscoderType() or DefaultTranscoder
                )[1]
            )).strip()

            self._items['video']['quality'] = (
                utils.menu(
                    'Default video quality',
                    self.qualities(),
                    self._items['video']['quality'] or self.defaultQuality()
                )[1]
            )

            DefaultTranscodeDir = (Path(self._items['base_output_dir']) /
                                   self.defaultVideoTranscodeSubpath())
            self._items['video']['transcode_output_dir'] = (
                utils.query(
                    'Default transcode directory',
                    (self._items['video']['transcode_output_dir'] or
                     str(DefaultTranscodeDir))
                )
            )

        VideoTaggers = [Tagger for Tagger in self.videoTaggers()
                            if found(Tagger)]
        if VideoTaggers:
            DefaultTagger = self.getDefaultVideoTagger(self.getVideoTranscoderType())
            DefaultTagger = (DefaultTagger if DefaultTagger in VideoTaggers
                             else VideoTaggers[0])
            self._items['video']['tagger'] = str(sh.which(
                utils.menu(
                    'Default video tagger',
                    VideoTaggers,
                    self.getVideoTaggerType() or DefaultTagger
                )[1]
            )).strip()

        self.write(ConfigPath)

    def _create(self):
        """Create an empty config file.

        :returns: Tuple of a dictionary containing the empty config contents and
        the path to the created config file

        """

        ConfigPath = Path(utils.menu(
            'Config file location',
            [ str(Path.home() / Subpath)
              for Subpath in self.userConfigSearchSubpaths() ],
            str(Path.home() / self.defaultUserConfigSubpath())
        )[1])

        ConfigDict = {
            'musicbrainz': {
                'user': '',
                'password_cmd': '',
            },
            'base_output_dir': '',
            'audio': {
                'quality': '',
                'archiver': '',
                'archive_transcoder': '',
                'ripper': '',
                'ripper_delay': '',
                'ripper_args': [],
                'archive_output_dir': '',
                'transcoder': '',
                'transcode_output_dir': '',
                'tagger': '',
            },
            'video': {
                'quality': '',
                'archiver': '',
                'archive_transcoder': '',
                'ripper': '',
                'archive_output_dir': '',
                'transcoder': '',
                'transcode_output_dir': '',
                'tagger': '',
            }
        }

        ConfigPath.parent.mkdir(exist_ok=True, parents=True)

        self._items = ConfigDict
        self.write(ConfigPath)

        return ConfigPath

    def __setitem__(self, key, item):
        self._items[key] = item

    def __getitem__(self, key):
        return self._items[key]

    def __repr__(self):
        return repr(self._items)

    def __len__(self):
        return len(self._items)

    def __delitem__(self, key):
        del self._items[key]

    def copy(self):
        return self._items.copy()

    def has_key(self, k):
        return k in self._items

    def keys(self):
        return self._items.keys()

    def values(self):
        return self._items.values()

    def items(self):
        return self._items.items()

    def __cmp__(self, dict_):
        return self.__cmp__(self._items, dict_)

    def __contains__(self, item):
        return item in self._items

    def __iter__(self):
        return iter(self._items)

    def __unicode__(self):
        return unicode(repr(self._items))



def readConfig() -> Config:
    return Config()
