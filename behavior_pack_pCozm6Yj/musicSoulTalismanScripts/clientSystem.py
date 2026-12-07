# -*- coding: utf-8 -*-

import mod.client.extraClientApi as clientApi

from musicSoulTalismanScripts.constants import ITEM_ID, USE_EVENT


class MusicSoulTalismanClientSystem(clientApi.GetClientSystemCls()):

    def __init__(self, namespace, system_name):
        super(MusicSoulTalismanClientSystem, self).__init__(namespace, system_name)
        print("[MusicSoulTalisman] client system loaded")
        self.ListenForEvent(
            clientApi.GetEngineNamespace(),
            clientApi.GetEngineSystemName(),
            "ClientItemTryUseEvent",
            self,
            self._on_try_use
        )

    @staticmethod
    def _item_name(item_dict):
        if not isinstance(item_dict, dict):
            return None
        return item_dict.get("newItemName") or item_dict.get("itemName")

    def _on_try_use(self, args):
        item_dict = args.get("itemDict")
        item_name = self._item_name(item_dict)
        print("[MusicSoulTalisman] client use item=%s" % item_name)
        if item_name != ITEM_ID:
            return

        args["cancel"] = True
        player_id = args.get("playerId") or clientApi.GetLocalPlayerId()
        if not player_id:
            return

        target = {"type": "None"}
        try:
            camera = clientApi.GetEngineCompFactory().CreateCamera(clientApi.GetLevelId())
            pick_data = camera.PickFacing() or {}
            pick_type = pick_data.get("type")
            if pick_type == "Entity" and pick_data.get("entityId"):
                target = {
                    "type": "Entity",
                    "entityId": pick_data.get("entityId")
                }
            elif pick_type == "Block":
                target = {
                    "type": "Block",
                    "blockPos": [
                        int(pick_data.get("x", 0)),
                        int(pick_data.get("y", 0)),
                        int(pick_data.get("z", 0))
                    ],
                    "face": int(pick_data.get("face", -1))
                }
        except Exception as error:
            print("[MusicSoulTalisman] PickFacing failed: %s" % error)

        self.NotifyToServer(USE_EVENT, {
            "playerId": player_id,
            "target": target
        })
