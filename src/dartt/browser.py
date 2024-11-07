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
from enum import Enum
import os
import pwd
import pyutmpx
import sh
import splinter
from typing import Callable
#import undetected_chromedriver as uc

import dartt.config as config
import dartt.utils as utils

class BrowserCommand(Enum):
    FILL = 1
    CLICK = 2
    CHECK = 3
    SELECT = 4

class BrowserSearch(Enum):
    ID = 1
    XPATH = 2

class Browser:
    def __init__(
            self,
            Config: config.Config
    ):
        self._Config = Config
        self._Host = None
        self._RemoteIP = None

        User = pwd.getpwuid(os.getuid()).pw_name

        for Utmp in pyutmpx.utmp:
            print(f'utmp: {Utmp}')
            if Utmp.type != pyutmpx.USER_PROCESS:
                continue
            if Utmp.user != User:
                continue
            self._Host = Utmp.host
            if Utmp.addr:
                print(f'Connected from {self._Host} {Utmp.addr}')
                self._RemoteIP = Utmp.addr
                break

        if self._RemoteIP:
            try:
                self._Driver = splinter.Browser(
                    driver_name='remote',
                    browser='Chrome',
                    command_executor=f'https://{self._RemoteIP}:4444/wd/hub',
                    keep_alive=True,
                )
            except Exception as E:
                print(f'Error connecting to remote browser: {E}')
                self._Driver = splinter.Browser('chrome')
        else:
            self._Driver = splinter.Browser('chrome')

    def getElementByID(self, Name: str):
        Element = self._Driver.find_by_id(Name)
        return Element

    def getElementByXPath(self, Name: str):
        Element = self._Driver.find_by_xpath(Name)
        return Element

    def doActions(self, Commands: list):
        for Action in Commands:
            Command = Action[0]
            Search = Action[1]

            if Search == BrowserSearch.ID:
                Name = Action[2]
                Element = self.getElementByID(Name)
            elif Search == BrowserSearch.XPATH:
                Name = Action[2]
                Element = self.getElementByXPath(Name)
            else:
                print(f'Unknown search type {Search}')
                break

            if not Element:
                print(f'Could not find page element {Name}')
                break

            if Command == BrowserCommand.FILL:
                Text = Action[3]
                Element.fill(Text)
            elif Command == BrowserCommand.CLICK:
                Element.click()
            elif Command == BrowserCommand.CHECK:
                Element.check()
            elif Command == BrowserCommand.SELECT:
                Text = Action[3]
                Element.select(Text)
            else:
                print(f'Unknown action {Command}')
                break

    def browse(self, URL: str, Commands: list, Login: Callable):
        print(f'Connecting to {URL}', flush=True)
        self._Driver.visit(URL)

        Login(self)

        self.doActions(Commands)
