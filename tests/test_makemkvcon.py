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

import filecmp
from pathlib import Path
import pyfakefs
import pytest
from tempfile import  TemporaryDirectory

from dartt.makemkvcon import MakeMKVCon
import dartt.utils as utils

from . import  common


def test_backup(
        fs,
        DefaultConfig,
        DefaultBDDrive,
        DefaultBD,
        DefaultMakeMKVTree,
        PatchedUDisksCtlFactory,
        PatchedDefaultBDPyUdev,
        PatchedDefaultMakeMKVConSubprocess,
):
    BD = common.MockBDTree()
    UDF = common.MockUDFTree()
    PatchedUDisksCtlFactory(BD, UDF)

    with TemporaryDirectory() as TempDir:
        ExpectedDir = Path(TempDir) / 'FakeMakeMKVFS'
        DefaultMakeMKVTree.make(ExpectedDir)

        MakeMKVConCmd = MakeMKVCon(
            DefaultConfig, '/usr/bin/makemkvcon', Path(TempDir)
        )

        OutputDir = MakeMKVConCmd.backupFromDisc(DefaultBDDrive, DefaultBD)

        assert OutputDir.exists()
        assert OutputDir.is_dir()

        DirCmp = filecmp.dircmp(OutputDir, ExpectedDir, shallow=False)
        DirCmp.report_full_closure()

        assert not DirCmp.diff_files
        assert not DirCmp.left_only
        assert not DirCmp.right_only


def test_info(
        fs,
        DefaultConfig,
        DefaultBDDrive,
        DefaultBD,
        DefaultMakeMKVTree,
        PatchedUDisksCtlFactory,
        PatchedDefaultBDPyUdev,
        PatchedDefaultMakeMKVConSubprocess,
):
    BD = common.MockBDTree()
    UDF = common.MockUDFTree()
    PatchedUDisksCtlFactory(BD, UDF)

    with TemporaryDirectory() as TempDir:
        ExpectedDir = Path(TempDir) / 'FakeMakeMKVFS'
        DefaultMakeMKVTree.make(ExpectedDir)

        MakeMKVConCmd = MakeMKVCon(
            DefaultConfig, '/usr/bin/makemkvcon', Path(TempDir)
        )

        Tracks = MakeMKVConCmd.getTrackInfo(
            DefaultBDDrive, DefaultBD, Path(TempDir)
        )
        Expected = common.getExpectedTVTracks(
            DefaultConfig, DefaultBD, Path(TempDir)
        )
        print(f'Expected: {Expected}')
        assert Tracks == Expected
