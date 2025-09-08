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

import itertools
from pathlib import Path
import pyfakefs
import pytest
from tempfile import  TemporaryDirectory
from typing import Any, Callable, Dict, Iterable, Sequence

from dartt.xorrisofs import Xorrisofs
import dartt.utils as utils

from . import  common


def test_create(
        fs,
        DefaultConfig,
        DefaultBDTree,
        PatchedUDisksCtlFactory,
        PatchedDefaultBDPyUdev,
        PatchedDefaultXorrisofsSubprocess,
):
    BD = common.MockBDTree()
    UDF = common.MockUDFTree()
    PatchedUDisksCtlFactory(BD, UDF)

    with TemporaryDirectory() as TempDir:
        BDDir = Path(TempDir) / 'backup'
        DefaultBDTree.make(BDDir)

        XorrISOFS = Xorrisofs(
            DefaultConfig, '/usr/bin/xorrisofs', Path(TempDir)
        )

        ISOFile = XorrISOFS.createFrom(BDDir)

        Expected = common.getExpectedISOOutput(DefaultBDTree)
        Output = common.getFileContents(ISOFile)

        assert Output == Expected
