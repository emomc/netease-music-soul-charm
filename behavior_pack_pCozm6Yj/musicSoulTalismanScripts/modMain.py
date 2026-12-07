# -*- coding: utf-8 -*-

from mod.common.mod import Mod
import mod.client.extraClientApi as clientApi
import mod.server.extraServerApi as serverApi

from musicSoulTalismanScripts.constants import CLIENT_SYSTEM, MOD_NAME, SERVER_SYSTEM


@Mod.Binding(name=MOD_NAME, version="1.0.0")
class MusicSoulTalismanMod(object):

    @Mod.InitClient()
    def init_client(self):
        clientApi.RegisterSystem(
            MOD_NAME,
            CLIENT_SYSTEM,
            "musicSoulTalismanScripts.clientSystem.MusicSoulTalismanClientSystem"
        )

    @Mod.InitServer()
    def init_server(self):
        serverApi.RegisterSystem(
            MOD_NAME,
            SERVER_SYSTEM,
            "musicSoulTalismanScripts.serverSystem.MusicSoulTalismanServerSystem"
        )

    @Mod.DestroyClient()
    def destroy_client(self):
        pass

    @Mod.DestroyServer()
    def destroy_server(self):
        pass
