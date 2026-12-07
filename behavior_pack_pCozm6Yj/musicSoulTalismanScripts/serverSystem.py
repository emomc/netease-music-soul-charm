# -*- coding: utf-8 -*-

import copy
import math

import mod.server.extraServerApi as serverApi

from musicSoulTalismanScripts.constants import (
    CLIENT_SYSTEM,
    ENTITY_ID,
    FULL_TIPS,
    ITEM_ID,
    MOD_NAME,
    SCHEMA_VERSION,
    STORAGE_KEY,
    USE_EVENT,
)


class MusicSoulTalismanServerSystem(serverApi.GetServerSystemCls()):

    REQUEST_COOLDOWN_TICKS = 6
    CAPTURE_DISTANCE = 8.0
    RAY_DISTANCE = 10
    GHAST_WIDTH = 4.0
    GHAST_HEIGHT = 4.0
    SPACE_EPSILON = 0.01

    def __init__(self, namespace, system_name):
        super(MusicSoulTalismanServerSystem, self).__init__(namespace, system_name)
        print("[MusicSoulTalisman] server system loaded")
        self._tick = 0
        self._last_request = {}
        self._factory = serverApi.GetEngineCompFactory()
        self._enum = serverApi.GetMinecraftEnum()
        self._level_id = serverApi.GetLevelId()

        self.ListenForEvent(
            MOD_NAME,
            CLIENT_SYSTEM,
            USE_EVENT,
            self,
            self._on_use_request
        )
        self.ListenForEvent(
            serverApi.GetEngineNamespace(),
            serverApi.GetEngineSystemName(),
            "StartRidingServerEvent",
            self,
            self._on_start_riding
        )

    def Update(self):
        self._tick += 1
        if self._tick % 900 == 0:
            oldest = self._tick - 900
            self._last_request = dict(
                (player_id, tick)
                for player_id, tick in self._last_request.items()
                if tick >= oldest
            )

    @staticmethod
    def _item_name(item_dict):
        if not isinstance(item_dict, dict):
            return None
        return item_dict.get("newItemName") or item_dict.get("itemName")

    @staticmethod
    def _tag_value(tag, default=None):
        if isinstance(tag, dict) and "__value__" in tag:
            return tag.get("__value__")
        return default

    def _storage_state(self, item_dict):
        user_data = item_dict.get("userData") if isinstance(item_dict, dict) else None
        if not isinstance(user_data, dict) or STORAGE_KEY not in user_data:
            return "empty", None

        root = user_data.get(STORAGE_KEY)
        if not isinstance(root, dict) or root.get("__type__") != 10:
            return "invalid", None
        value = root.get("__value__")
        if not isinstance(value, dict):
            return "invalid", None
        if self._tag_value(value.get("schema")) != SCHEMA_VERSION:
            return "invalid", None

        entity_tag = value.get("entity_nbt")
        if not isinstance(entity_tag, dict) or entity_tag.get("__type__") != 10:
            return "invalid", None
        entity_nbt = entity_tag.get("__value__")
        if not isinstance(entity_nbt, dict):
            return "invalid", None
        return "full", copy.deepcopy(entity_nbt)

    def _filled_item(self, item_dict, entity_nbt):
        result = copy.deepcopy(item_dict)
        user_data = result.get("userData")
        if not isinstance(user_data, dict):
            user_data = {}
        else:
            user_data = copy.deepcopy(user_data)
        user_data[STORAGE_KEY] = {
            "__type__": 10,
            "__value__": {
                "schema": {
                    "__type__": 3,
                    "__value__": SCHEMA_VERSION
                },
                "entity_nbt": {
                    "__type__": 10,
                    "__value__": copy.deepcopy(entity_nbt)
                }
            }
        }
        result["userData"] = user_data
        result["customTips"] = FULL_TIPS
        result["count"] = 1
        return result

    def _empty_item(self, item_dict):
        result = copy.deepcopy(item_dict)
        user_data = result.get("userData")
        if isinstance(user_data, dict):
            user_data = copy.deepcopy(user_data)
            user_data.pop(STORAGE_KEY, None)
            result["userData"] = user_data
        result["customTips"] = ""
        result["count"] = 1
        return result

    def _get_carried_item(self, player_id):
        component = self._factory.CreateItem(player_id)
        return component.GetPlayerItem(self._enum.ItemPosType.CARRIED, 0, True)

    def _write_carried_item(self, player_id, item_dict):
        try:
            component = self._factory.CreateItem(player_id)
            key = (self._enum.ItemPosType.CARRIED, 0)
            result = component.SetPlayerAllItems({key: item_dict})
            return isinstance(result, dict) and bool(result.get(key))
        except Exception as error:
            print("[MusicSoulTalisman] carried item write failed: %s" % error)
            return False

    def _message(self, player_id, text, color=u"§f"):
        try:
            self._factory.CreateMsg(player_id).NotifyOneMessage(player_id, text, color)
        except Exception as error:
            print("[MusicSoulTalisman] message failed: %s" % error)

    def _tip(self, player_id, text):
        try:
            self._factory.CreateGame(player_id).SetOneTipMessage(player_id, text)
        except Exception:
            self._message(player_id, text)

    def _player_context(self, player_id):
        foot_pos = self._factory.CreatePos(player_id).GetFootPos()
        rotation = self._factory.CreateRot(player_id).GetRot()
        dimension = self._factory.CreateDimension(player_id).GetEntityDimensionId()
        if foot_pos is None or rotation is None or dimension is None:
            return None
        direction = serverApi.GetDirFromRot(rotation)
        if direction is None:
            return None
        eye_pos = (foot_pos[0], foot_pos[1] + 1.62, foot_pos[2])
        return {
            "foot": foot_pos,
            "eye": eye_pos,
            "direction": direction,
            "dimension": dimension
        }

    def _ray_hits(self, context, distance):
        try:
            return serverApi.getEntitiesOrBlockFromRay(
                context["dimension"],
                context["eye"],
                context["direction"],
                distance,
                False,
                self._enum.RayFilterType.BothEntitiesAndBlock
            ) or []
        except Exception as error:
            print("[MusicSoulTalisman] server ray failed: %s" % error)
            return []

    @staticmethod
    def _distance_squared(pos_a, pos_b):
        return sum((float(pos_a[i]) - float(pos_b[i])) ** 2 for i in range(3))

    def _on_start_riding(self, args):
        player_id = args.get("actorId")
        target_id = args.get("victimId")
        if not player_id or not target_id:
            return

        try:
            item_dict = self._get_carried_item(player_id)
            print(
                "[MusicSoulTalisman] riding event actor=%s victim=%s item=%s"
                % (player_id, target_id, self._item_name(item_dict))
            )
            if self._item_name(item_dict) != ITEM_ID:
                return
            if self._factory.CreateEngineType(target_id).GetEngineTypeStr() != ENTITY_ID:
                return
        except Exception as error:
            print("[MusicSoulTalisman] riding interaction check failed: %s" % error)
            return

        args["cancel"] = True
        self._handle_use(
            player_id,
            {
                "type": "Entity",
                "entityId": target_id
            },
            True
        )

    def _on_use_request(self, args):
        sender_id = args.get("__id__")
        claimed_id = args.get("playerId")
        if sender_id and claimed_id and sender_id != claimed_id:
            return
        player_id = sender_id or claimed_id
        if not player_id:
            return

        target = args.get("target") if isinstance(args.get("target"), dict) else {}
        self._handle_use(player_id, target)

    def _handle_use(self, player_id, target, bypass_cooldown=False):
        last_tick = self._last_request.get(player_id)
        if (
            not bypass_cooldown
            and last_tick is not None
            and self._tick - last_tick < self.REQUEST_COOLDOWN_TICKS
        ):
            return
        self._last_request[player_id] = self._tick

        try:
            item_dict = self._get_carried_item(player_id)
            if self._item_name(item_dict) != ITEM_ID:
                return

            state, entity_nbt = self._storage_state(item_dict)
            if state == "invalid":
                self._message(player_id, u"乐魂护符中的数据已损坏，内容未改变。", "§c")
                return

            if state == "empty":
                self._capture(player_id, item_dict, target)
            elif target.get("type") == "Entity":
                self._tip(player_id, u"乐魂护符已装有善念恶魂，不能再次收取。")
            else:
                self._release(player_id, item_dict, entity_nbt, target)
        except Exception as error:
            print("[MusicSoulTalisman] request failed: %s" % error)
            self._message(player_id, u"乐魂护符操作失败，内容未改变。", "§c")

    def _capture(self, player_id, original_item, target):
        target_id = target.get("entityId") if target.get("type") == "Entity" else None
        if not target_id:
            self._tip(player_id, u"请对准存活的善念恶魂使用乐魂护符。")
            return

        context = self._player_context(player_id)
        if context is None:
            self._message(player_id, u"无法读取玩家位置，收取已取消。", "§c")
            return

        hits = self._ray_hits(context, int(self.CAPTURE_DISTANCE))
        first_hit = hits[0] if hits else None
        if not first_hit or first_hit.get("type") != "Entity" or first_hit.get("entityId") != target_id:
            self._tip(player_id, u"目标不在可收纳范围内，或视线被遮挡。")
            return
        hit_pos = first_hit.get("hitPos")
        if hit_pos and self._distance_squared(context["eye"], hit_pos) > self.CAPTURE_DISTANCE ** 2:
            self._tip(player_id, u"目标距离过远。")
            return

        game = self._factory.CreateGame(self._level_id)
        if not game.IsEntityAlive(target_id):
            self._tip(player_id, u"这里只能收纳存活的善念恶魂。")
            return
        if self._factory.CreateEngineType(target_id).GetEngineTypeStr() != ENTITY_ID:
            self._tip(player_id, u"这里只能收纳存活的善念恶魂。")
            return
        target_dimension = self._factory.CreateDimension(target_id).GetEntityDimensionId()
        if target_dimension != context["dimension"]:
            self._tip(player_id, u"目标不在当前维度。")
            return

        riders = self._factory.CreateRide(target_id).GetRiders()
        if riders:
            self._tip(player_id, u"该善念恶魂仍有乘客，无法收纳。")
            return
        leash_holder = self._factory.CreateEntityDefinitions(target_id).GetLeashHolder()
        if leash_holder not in (None, -1, "-1", ""):
            self._tip(player_id, u"该善念恶魂仍被拴绳牵引，无法收纳。")
            return

        entity_definitions = self._factory.CreateEntityDefinitions(target_id)
        entity_nbt = entity_definitions.GetEntityNBTTags()
        if not isinstance(entity_nbt, dict):
            self._message(player_id, u"无法读取善念恶魂数据，收取已取消。", "§c")
            return

        filled_item = self._filled_item(original_item, entity_nbt)
        self._write_carried_item(player_id, filled_item)
        verify_item = self._get_carried_item(player_id)
        if self._storage_state(verify_item)[0] != "full":
            self._restore_empty_item(player_id, original_item)
            self._message(player_id, u"乐魂护符写入校验失败，善念恶魂未被收取。", "§c")
            return

        if self.DestroyEntity(target_id) or not self._factory.CreateGame(self._level_id).IsEntityAlive(target_id):
            self._tip(player_id, u"已将善念恶魂收纳进乐魂护符。")
            return

        if self._restore_empty_item(player_id, original_item):
            self._message(player_id, u"无法移除善念恶魂，乐魂护符已恢复为空。", "§c")
            return

        if self.DestroyEntity(target_id) or not self._factory.CreateGame(self._level_id).IsEntityAlive(target_id):
            self._tip(player_id, u"已将善念恶魂收纳进乐魂护符。")
            return
        self._message(player_id, u"收取事务恢复失败，请立即退出存档并检查日志。", "§c")

    def _restore_empty_item(self, player_id, original_item):
        for _attempt in range(2):
            if not self._write_carried_item(player_id, original_item):
                continue
            verify_item = self._get_carried_item(player_id)
            if self._storage_state(verify_item)[0] == "empty":
                return True
        return False

    def _release(self, player_id, original_item, entity_nbt, target):
        context = self._player_context(player_id)
        if context is None:
            self._message(player_id, u"无法读取玩家位置，释放已取消。", "§c")
            return

        hits = self._ray_hits(context, self.RAY_DISTANCE)
        first_hit = hits[0] if hits else None
        candidates = []
        if target.get("type") == "Block":
            candidates = self._block_candidates(target, first_hit)
            if not candidates:
                self._tip(player_id, u"点击位置校验失败，请重新对准方块。")
                return
        else:
            candidates = self._air_candidates(context)

        safe_pos = None
        for candidate in candidates:
            if self._is_space_safe(candidate, context["dimension"]):
                safe_pos = candidate
                break
        if safe_pos is None:
            self._tip(player_id, u"附近没有足够的安全空间，护符内容未改变。")
            return

        spawned_id = self.CreateEngineEntityByNBT(
            copy.deepcopy(entity_nbt),
            safe_pos,
            None,
            context["dimension"],
            False,
            None
        )
        if not spawned_id:
            self._message(player_id, u"善念恶魂创建失败，护符内容未改变。", "§c")
            return

        empty_item = self._empty_item(original_item)
        self._write_carried_item(player_id, empty_item)
        verify_item = self._get_carried_item(player_id)
        if self._storage_state(verify_item)[0] == "empty":
            self._tip(player_id, u"已释放善念恶魂。")
            return

        if self._destroy_with_retry(spawned_id):
            self._message(player_id, u"无法清空乐魂护符，已撤销本次释放。", "§c")
            return

        self._write_carried_item(player_id, empty_item)
        verify_item = self._get_carried_item(player_id)
        if self._storage_state(verify_item)[0] == "empty":
            self._tip(player_id, u"已释放善念恶魂。")
            return
        self._message(player_id, u"释放事务恢复失败，请立即退出存档并检查日志。", "§c")

    def _destroy_with_retry(self, entity_id):
        for _attempt in range(2):
            if self.DestroyEntity(entity_id) or not self._factory.CreateGame(self._level_id).IsEntityAlive(entity_id):
                return True
        return False

    def _block_candidates(self, target, first_hit):
        if not first_hit or first_hit.get("type") != "Block":
            return []
        client_pos = target.get("blockPos")
        server_pos = first_hit.get("pos")
        hit_pos = first_hit.get("hitPos")
        face = target.get("face")
        if not isinstance(client_pos, (list, tuple)) or len(client_pos) != 3:
            return []
        if not isinstance(server_pos, (list, tuple)) or len(server_pos) != 3:
            return []
        if tuple(int(value) for value in client_pos) != tuple(int(value) for value in server_pos):
            return []
        if face not in (0, 1, 2, 3, 4, 5) or not hit_pos:
            return []
        if not self._face_matches_hit(face, server_pos, hit_pos):
            return []

        block_x, block_y, block_z = [float(value) for value in server_pos]
        hit_x, hit_y, hit_z = [float(value) for value in hit_pos]
        half_width = self.GHAST_WIDTH / 2.0 + 0.05
        if face == 0:
            return [(hit_x, block_y - self.GHAST_HEIGHT - 0.05, hit_z)]
        if face == 1:
            return [(hit_x, block_y + 1.05, hit_z)]

        base_y = hit_y - self.GHAST_HEIGHT / 2.0
        y_offsets = (0.0, 2.0, -2.0)
        if face == 2:
            return [(hit_x, base_y + offset, block_z - half_width) for offset in y_offsets]
        if face == 3:
            return [(hit_x, base_y + offset, block_z + 1.0 + half_width) for offset in y_offsets]
        if face == 4:
            return [(block_x - half_width, base_y + offset, hit_z) for offset in y_offsets]
        return [(block_x + 1.0 + half_width, base_y + offset, hit_z) for offset in y_offsets]

    @staticmethod
    def _face_matches_hit(face, block_pos, hit_pos):
        block_x, block_y, block_z = [float(value) for value in block_pos]
        hit_x, hit_y, hit_z = [float(value) for value in hit_pos]
        distances = {
            0: abs(hit_y - block_y),
            1: abs(hit_y - (block_y + 1.0)),
            2: abs(hit_z - block_z),
            3: abs(hit_z - (block_z + 1.0)),
            4: abs(hit_x - block_x),
            5: abs(hit_x - (block_x + 1.0))
        }
        return face in distances and distances[face] <= 0.08

    def _air_candidates(self, context):
        result = []
        eye_x, eye_y, eye_z = context["eye"]
        dir_x, dir_y, dir_z = context["direction"]
        for distance in (6.0, 8.0, 10.0):
            result.append((
                eye_x + dir_x * distance,
                eye_y + dir_y * distance - 1.0,
                eye_z + dir_z * distance
            ))
        return result

    def _is_space_safe(self, pos, dimension):
        half_width = self.GHAST_WIDTH / 2.0
        epsilon = self.SPACE_EPSILON
        min_pos = (
            pos[0] - half_width + epsilon,
            pos[1] + epsilon,
            pos[2] - half_width + epsilon
        )
        max_pos = (
            pos[0] + half_width - epsilon,
            pos[1] + self.GHAST_HEIGHT - epsilon,
            pos[2] + half_width - epsilon
        )

        try:
            game = self._factory.CreateGame(self._level_id)
            entities = game.GetEntitiesInSquareArea(None, min_pos, max_pos, dimension)
            if entities is None or len(entities) > 0:
                return False

            block_info = self._factory.CreateBlockInfo(self._level_id)
            min_x = int(math.floor(min_pos[0]))
            min_y = int(math.floor(min_pos[1]))
            min_z = int(math.floor(min_pos[2]))
            max_x = int(math.floor(max_pos[0]))
            max_y = int(math.floor(max_pos[1]))
            max_z = int(math.floor(max_pos[2]))
            for x in range(min_x, max_x + 1):
                for y in range(min_y, max_y + 1):
                    for z in range(min_z, max_z + 1):
                        block_pos = (x, y, z)
                        if block_info.GetBlockNew(block_pos, dimension) is None:
                            return False
                        if block_info.GetLiquidBlock(block_pos, dimension):
                            return False
                        if block_info.GetBlockCollision(block_pos, dimension):
                            return False
            return True
        except Exception as error:
            print("[MusicSoulTalisman] space check failed: %s" % error)
            return False
