---
title: Switch 版構建
parent: 紅寶石、藍寶石與綠寶石
nav_order: 3
nav_exclude: true
search_exclude: true
app_exclude: true
---

# 給 Switch 火紅應用用的綠寶石

這個 Switch 版構建就是 pret/pokeemerald，加上從 pokefirered 移植過來的 `REVISION >= 0xA` 改動，連結時讓火紅/葉綠應用的載入期補丁正好落在綠寶石的無線驅動上。它代替火紅卡帶運行：在模擬主機上它能存檔、收神秘禮物、交換，也能對著 pokeldn 的主持端用聯盟室。`tools/rse/pokeemerald_switch.patch` 是針對 pret 提交 `731ad5bf` 的移植補丁；`tools/rse/emerald_switch_build.py` 負責應用並構建它。

## 應用對卡帶的要求

英文 Switch 火紅 ROM 就是 pret/pokefirered 的 `make compare_firered_switch`（見 [ROM 映射表](frlg_rom_map.md#the-cartridge-image)）；移植就是那個構建與 REVISION 1 之間的差異，施加到綠寶石裡同一批文件上。

- **系統調用。** 應用提供 `swi 0x40..0x62`（Sloop 調用，見[在主機上運行代碼](frlg_rom.md)）。`src/sloopsvc.c` 是 pokefirered 的原樣文件：無線適配器調用（`0x42..0x53`）、`WriteSector`（`0x48`）、`ReplaceSector`（`0x56`）、`FinishSave`（`0x4C`）、家長控制（`0x54`）、髒詞過濾（`0x4D`）、`SetSaveBlock2`（`0x55`）、`SetStarter`（`0x57`）、`SetActivity`（`0x61`）和 `IncrementLinkError`（`0x62`）。
- **存檔。** 應用只在 `svc_FinishSave` 時把快閃記憶體鏡像寫進存儲。這個構建通過 `svc_WriteSector`/`svc_ReplaceSector` 寫扇區，並在 pokefirered 調用 `svc_FinishSave` 的地方調用它：`HandleSavingData` 末尾、特殊的存檔扇區、最後一個鏈路存檔扇區。
- **固定地址上的驅動。** 載入時應用會在卡帶自己的 `Sio32IDMain + 0x12E`、`IntrSIO32 + 8` 和 `IntrSIO32 + 0x71C` 處打三個指令補丁（見[斷點鉤子](frlg_rom.md#the-breakpoint-hooks)）。`ld_script_switch.ld` 把 `librfu_sio32id.o` 與 `librfu_intr.o`（`+0x30C`）放進一個位於卡帶對應地址的 `sloop_rfu` 段；除字面量指針與 `bl` 偏移外，這些代碼字節就是火紅的。

| 卡帶 | `librfu_sio32id.o` | | 卡帶 | `librfu_sio32id.o` |
|---|---|---|---|---|
| BPRE | `0x081E2814` | | BPGE | `0x081E27F0` |
| BPRF | `0x081E1568` | | BPGF | `0x081E1544` |
| BPRD | `0x081E702C` | | BPGD | `0x081E7008` |
| BPRI | `0x081E0200` | | BPGI | `0x081E01DC` |
| BPRS | `0x081E28C8` | | BPGS | `0x081E28A4` |
| BPRJ | `0x081C66EC` | | BPGJ | `0x081C66C8` |

日版的這兩個地址落在綠寶石的 `.text` 裡面，所以那兩版卡帶不做構建。

## 補丁改了什麼

每處改動都包在 `#if REVISION >= 0xA` 裡，所以 `make compare` 仍然與 pret 的 ROM 一致。

| 區域 | 文件 |
|---|---|
| 構建 | `Makefile`（`REVISION`、`SWITCH_CART`、地址表、`make emerald_switch`）、`ld_script_switch.ld`、`sym_common.txt` |
| 系統調用 | `include/sloopsvc.h`、`src/sloopsvc.c` |
| 適配器庫與鏈路管理 | `librfu.h`（版本 1028）、`librfu_rfu.c`、`AgbRfu_LinkManager.{c,h}`：那批 svc 調用、更長的周期、關閉鏈路恢復 |
| 鏈路層 | `link_rfu_2.c`（rev10 的超時、重新播種、`svc_51` 上的重載與軟復位）、`link_rfu_3.c`（ASCII 表）、`link.c`（錯誤畫面、`HandleLinkConnection`） |
| 聯盟室 | `union_room.c`（主持與加入組的狀態機、活動上報、家長控制）、`union_room_chat.c` 與 `naming_screen.c`（髒詞過濾）、`union_room_player_avatar.c`、`union_room_battle.c` |
| 存檔 | `save.c`、`load_save.c`、`main.c`（`svc_SetSaveBlock2`、黑色背板、軟復位時不等待適配器） |
| 保護性檢查 | `cable_club.c`、`trade.c`、`field_screen_effect.c`、`menu.c`、`task.c`、`wireless_communication_status_screen.c`、`mystery_gift_menu.c`、`battle_setup.c`（`svc_SetStarter`） |

沒有移植的部分：pokefirered 的片頭配色、狀態畫面的計數、鏈路測試的移除、名人堂票券、樹果修復、中毒閃屏速度、多選默認值和 `NDEBUG`。交換仍保留綠寶石的五輪交換後待機（見[交換](rse_link.md#trade)）。

## 構建

需要 pret/agbcc、arm-none-eabi binutils 和一個 C 預處理器。

    ./.venv/bin/python tools/rse/emerald_switch_build.py --tree ~/pokeemerald_switch --agbcc ~/agbcc \
        --cart BPRE --cpp /opt/homebrew/bin/cpp-16 --compare

`--tree` 指定的目錄不存在時會自動克隆，並檢出到基線提交。`--agbcc` 會把 agbcc 的 `install.sh` 跑進那個目錄。`--compare` 還會額外構建 REVISION 0 並跑 pret 的 sha1 校驗。如果連結腳本把 `librfu_sio32id.o` 放到了卡帶地址以外，工具會拒絕這個 ROM。Homebrew 裡沒有 `arm-none-eabi-cpp`；用 `--cpp` 指定另一個。

從一個全新克隆出發，BPRE 構建的 sha1 是 `4e0a7e203e761cbb861ec65e98b31d6657083865`，REVISION 0 構建則通過 `pokeemerald.gba: OK`。

## 運行它

應用每次啟動都從自己的 RomFS 載入 ROM（見 [ROM 映射表](frlg_rom_map.md)），所以在那個路徑上放一個 LayeredFS 文件就能替換卡帶，直到把它刪掉。`tools/rse/rom_mod.py` 可以把這樣一個文件裝進模擬器的 mod 目錄或 Atmosphere 的 SD 卡：

    ./.venv/bin/python tools/rse/rom_mod.py install pokeemerald_switch_BPRE.gba --title 0100554023408000
    ./.venv/bin/python tools/rse/rom_mod.py install pokeemerald_switch_BPRE.gba --title 0100554023408000 --sd /Volumes/SWITCH
    ./.venv/bin/python tools/rse/rom_mod.py remove --title 0100554023408000

ROM 必須與該標題的卡帶相符：英文火紅用 BPRE（`0100554023408000`），法版火紅用 BPRF（`01004B3023412000`）。遊戲沿用該標題的存檔文件名（`FireRed_e.sav`）；綠寶石存檔與火紅存檔不能共用同一個文件，所以先把火紅的存檔備份好。

在模擬主機上（英文火紅，BPRE 構建），綠寶石以 60 FPS 啟動，不顯示電池耗盡提示，能存檔，重啟後也能讀回存檔。把模擬器的 LDN 指向 Mac 時，主持端的 `--over-ip` 可以為它服務（見[交換與聯盟室](rse_link.md)、[神秘禮物](rse_gift.md)）。

## 測試存檔

這些鏈路功能都藏在劇情標誌位後面。`tools/rse/emerald_save.py` 會編輯遊戲實際載入的那個槽位並重算校驗和（見[存檔](rse.md#the-save)）：

    ./.venv/bin/python tools/rse/emerald_save.py FireRed_e.sav --link-ready --copy-party-mon 0

| 標誌位 | 打開什麼 |
|---|---|
| `FLAG_SYS_POKEDEX_GET` `0x861` | 寶可夢中心 2 樓的店員 |
| `FLAG_SYS_MYSTERY_GIFT_ENABLE` `0x8DB` | 標題菜單裡的 MYSTERY GIFT |

`--link-ready` 會把兩者都置上，並設一個到古辰鎮寶可夢中心 2 樓（地圖組 2、地圖 3、x 5、y 4）的繼續傳送點。`--copy-party-mon N` 會用新的 PID 複製一份第 N 號隊伍的寶可夢追加到隊尾，這樣只有一隻寶可夢的存檔也能交換。圖鑑標誌位只讓 POKéDEX 菜單出現，裡面沒有任何見過或捕捉的記錄。

## 不用 Atmosphere 的投遞方式

裝了 Atmosphere 的主機可以直接吃 LayeredFS 文件（見[運行它](#running-it)）。未破解的主機只讀該標題籤過名的 RomFS，所以只能在遊戲內部、每次啟動時，通過存檔傳輸所用的同一條神秘禮物原生代碼通路，把 ROM 寫進正在運行的那份 ROM 副本（見[存檔備份與恢復](frlg_gift.md#save-backup-and-restore)）。

三個機制都已實測，支撐起整個設計：

- 帶 `r0 = 0xFA000 + n`（n 在 0..0xFFF）的 `swi 0x48` 會把 4 KB 從客戶機內存裡的源地址寫進 ROM 副本的 `0x08000000 + n * 0x1000`，覆蓋全部 16 MB（見[快閃記憶體扇區通路](frlg_rom.md#the-flash-sector-path)）。
- 這樣寫進去的代碼能跑：一份複製到 `0x083FF000` 的例程在被跳轉過去時執行了（見 [frlg_rom.md](frlg_rom.md#the-flash-sector-path)）。
- 存檔傳輸把壓縮數據拆成許多條神秘禮物消息，流進 EWRAM 裡一塊常駐區域，每次解壓 `0x800` 字節並寫入一個扇區，每條消息大約 1 KB 的 token（見[存檔備份與恢復](frlg_gift.md#save-backup-and-restore)）。

ROM 傳輸就是那條流水線，只是把寫入目標從快閃記憶體扇區（0..13）換成 ROM 摺疊區（`0xFA000 + n`），並且最後是啟動而不是存檔。每次啟動都要重來一遍，因為應用每次啟動都會從 RomFS 重新載入 ROM 副本。

### 火紅副本

兩個遊戲使用相同的 32 個扇區、相同的頁腳和相同的兩個 14 扇區槽位。它們的塊在兩個 id 上不同：

| id | 綠寶石 | 火紅、葉綠 |
|---|---|---|
| 0 | `0xF2C` | `0xF24` |
| 4 | `0xF08` | `0xEE8` |

火紅扇區的尾部是零，因此火紅副本能通過綠寶石的校驗和。綠寶石副本會在 id 4 上無法通過
火紅的校驗：`ResetWaldaWallpaper` 在 `0x3D70` 處填充 `waldaPhrase.colors`，這已越過火紅的
SaveBlock1。某個槽位只要有一個 id 校驗失敗就是 `SAVE_STATUS_ERROR`；原版火紅隨後會列印
「The save file is corrupted.」和「The previous save file will be loaded.」，並載入另一個槽位。
兩個槽位都失敗時，它會列印「The save file has been deleted...」，只提供 NEW GAME，並在新遊戲
存檔前不改動文件（[main_menu.c:232]）。從此這臺主機收不到任何神秘禮物。

未打補丁時，綠寶石按 `gSaveCounter % 2` 交替使用槽位，因此它在 `--save-restore-emerald`
之後的第一次存檔會落在火紅的槽位上。構建保留那個槽位（`save.c` 中的 `sFireRedSlot`，
`REVISION >= 0xA`）：

- `GetSaveValidStatus` 也會用火紅的塊檢查每個扇區。14 個扇區全部通過的槽位計為
  `SAVE_STATUS_EMPTY`，因此綠寶石永遠不會載入火紅副本；兩個都通過時，保留計數器較大的那個。
- `gSaveCounter` 每次遞增都會跳過該槽位的奇偶性，並在沒有綠寶石副本時從另一個奇偶性開始。
  綠寶石的副本留在一個槽位裡；`svc_FinishSave` 會整份寫入快閃記憶體鏡像，所以在這個應用上第二份
  綠寶石副本並不會更安全。

在模擬主機上用英文火紅實測：

| 寫入前晶片 | 運行內容 | 寫入後晶片 | 下次啟動 |
|---|---|---|---|
| 兩個槽位都是綠寶石 | 原版火紅 | 不變 | 「The save file has been deleted...」，僅有 NEW GAME |
| 火紅 194，綠寶石 195 | 在綠寶石中存檔兩次 | 火紅 194 逐字節不變，綠寶石 199 | 火紅：兩條消息，然後 CONTINUE 與 MYSTERY GIFT；綠寶石：在其存檔上 CONTINUE |
| 火紅 194 與 193 | 綠寶石、NEW GAME、存檔一次 | 火紅 194 逐字節不變，綠寶石 3 | 綠寶石：在新遊戲上 CONTINUE |

沒有綠寶石副本時，菜單只提供 NEW GAME 和 OPTION。在火紅中存檔會寫入它載入副本旁的槽位，
並替換綠寶石的副本。`--save-restore-emerald` 會從運行中的遊戲讀取 `gSaveCounter` 來找到
火紅的槽位：綠寶石副本可以持有晶片上最高的計數器（`asm/save-restore.s`、
`sav.sectors_to_write`）。

### ROM 傳輸

`bin/frlg_mg_host.py --rom-transfer ROM` 會跑它（`pokeldn.frlg.gift.rom_transfer`、`asm/rom-transfer.s`；`--rom-no-boot` 在校驗後停下）。一次會話是：

1. 裝載負載，同時停掉 m4a 引擎（把 `gSoundInfo.ident` 和 `SOUNDCNT_X` 清零）：否則音樂會去讀正在被替換的那份 ROM 裡的歌曲與波形數據；
2. 對 ROM 副本的全部 4096 個塊做哈希（`h = rotl(h, 1) ^ word`，每幀 32 個塊）；
3. 把哈希與鏡像不同的每個塊寫下去，每 62 條消息一個確認，每塊都經 ROM 窗口讀回校驗；連續的同字節塊會合併成一條填充消息，一次最多八塊；
4. 再對所有塊哈希一遍並比對；
5. 發送啟動操作：關掉 `IME` 與四個 DMA 通道，把暫存的塊移到正確位置，鏡像之後的塊變成 `0xFF`，然後 `swi 0x00`。

因為有哈希這一遍，被打斷的會話能在同一次應用啟動內續傳：下一次會話只寫仍然不同的那些塊。

在模擬的英文火紅上經 IP 主持端實測：把火紅鏡像的三個標題畫面調色板改色（塊 `0xEAB`、`0xEAD`、`0xEAE`），這三個塊被就地寫入，151 個活動塊被暫存到 `0xEB1`，校驗通過，啟動操作之後主機經過片頭重啟，進了改過色的標題畫面。

完整的 BPRE 綠寶石構建也曾在模擬英文火紅上流式傳輸並啟動成功：3073 個塊就地寫入，157 個活動塊暫存到 `0xE3D`，3,691,122 字節的 LZMA 分成 4268 條消息（`--block-repeat 1 --inter-block-gap-frames 8`，消息按 10 幀解碼量切分），校驗一次通過，啟動操作在 3 小時 12 分時發出，隨後是綠寶石的片頭和它在火紅應用裡的標題畫面。過了標題，綠寶石列印了「內部電池已耗盡。遊戲仍可進行。」和「但基於時鐘的事件將不再發生。」，然後是一個主菜單，在火紅的存檔文件上提供 CONTINUE（玩家名與遊戲時間都讀了回來，0 枚徽章）。通過 LayeredFS 在啟動時載入的綠寶石不顯示電池提示；應用啟動流程裡哪一步設置了時鐘目前不明。

### ROM 鏡像

ROM 副本帶著應用打的三個 librfu 補丁（見[斷點鉤子](frlg_rom.md#the-breakpoint-hooks)），而卡帶文件本身沒有這些補丁。寫鏡像時會在卡帶的 `librfu_sio32id.o` 對應位置（`builds.SIO32ID`，偏移 `+0x12E`、`+0x314`、`+0xA28`；十二版卡帶都核對過那裡的字節）施加同樣的補丁。如果鏡像裡那幾處的字節不是該卡帶的指令，就會被拒絕：補丁會落到別的代碼上。

### LZMA 流

用 `--rom-base` 指定主機自己的卡帶 ROM 後，塊會以 LZMA（lc 0、lp 0、pb 2，`pokeldn.frlg.gift.rom_lzma`）編碼，而不是用遊程與字面量 token。字典就是主機上那份副本本身：16 MB 以下的虛擬位置指向副本的字節，超出部分指向流的輸出。從 0 到仍需寫入的最高塊，每一塊都要產出，按主持端先寫 `0xFFD` 與 `0xFFE` 兩個 ROM 塊這樣的順序排列：先做一遍不限可用性的掃描，記下每個塊從哪些副本塊複製，然後讓一個塊排在它取用 8 字節以上的任何副本塊之前（拓撲排序，塊號大的優先）。只有當某個副本塊仍保持著掃描時看到的內容時，匹配才允許指向它：還沒被流覆蓋、是活動塊，或者從未被觸碰。匹配會在它不得讀取的塊之前停下；匹配之後的一個字面量，按主機在那個位置的字節編碼。

解碼器（`asm/rom-lzma.c`，用 clang 編譯出的 1768 字節 Thumb）從 ROM 塊 `0xFFF` 運行，那一塊由主持端最先寫入，啟動時的填充會用順序表把它清掉。它的狀態連同 5.2 KB 概率表共 6.9 KB，放在 `gDecompressionBuffer + 0x2000`。它每幀解大約一千字節（在 unicorn 下每次調用最多 98,000 條指令），在一條消息被消費完之前返回 0，於是客戶端下一幀再調它。解完的塊用 `swi 0x48` 寫入並讀回校驗。主持端在工作進程裡編碼，同時用單塊掃描讓鏈路保持忙碌。

主機在還在跑上一條消息時會丟掉新到的鏈路塊。編碼器記錄解碼器每字節流的開銷（一個符號 6 單位，一個複製的字節 1 單位，每幀 1000 單位）；一個符號要等解碼器攢夠 20 字節的前瞻才開始解，也就是比編碼器的計數超前 25 字節，所以它的工作量落在送來這些字節的那條消息上。每條數據消息攜帶它引起的解碼幀數再加 6 幀；下一條消息的頭塊可以在解碼期間到達，它的第二塊只能更晚。一小段流如果對應一長串 `0xFF`，可能解上一百多幀。

| 綠寶石（BPRE）的編碼方式 | 字節 |
|---|---|
| 遊程與字面量 | 11,667,649 |
| 遊程與字面量，外加從任何仍有效的 ROM 字節取用的複製 token（離線） | 9,081,120 |
| 對著主機副本的 LZMA，降序排列（57 段，編碼耗時 26 秒） | 3,691,122 |
| 同一種編碼，參照順序（離線） | 3,206,459 |
| 不限可用性的 LZMA，貪心（離線下界） | 3,027,095 |

### 活動塊

會話要運行火紅自己的鏈路與神秘禮物代碼，而它正在覆蓋這份副本。這些塊最後寫：新字節先寫進兩份鏡像之外的暫存塊（BPRE 上是 `0xEB1` 到 `0xFFF`，共 335 塊），再由啟動操作搬過去。

英文火紅（BPRE）的這套集合是 157 塊，見 `pokeldn/frlg/data/rom_live_blocks.json`：一次模擬會話會執行的函數（傳輸過程中對 GBA `pc` 採了 2.16 億次宿主側樣本，落在 327 個函數、53 個塊裡）、它們的直接被調者，以及它們字面量池指到的數據。把副本其餘所有塊都填成 `0xFF` 後，一次模擬英文火紅會話照樣完成了寫入和校驗，並列印了結束消息。再順著數據指針往外收，幾乎能覆蓋整個 ROM（兩級就到 3380 塊）。其餘十一版卡帶沒有實測集合，會被拒絕。

### 速率

模擬英文火紅經 IP 主持端：完整哈希一遍要 120 秒（每 32 塊的回答 0.6 秒）；一條 1 KB 的數據消息要 6.3 秒（160 B/s）；2077 個塊作為填充消息花了 400 秒。在默認節奏下，一個 252 字節的鏈路塊約耗 80 幀：21 個分片各發兩遍（`block_repeat`），加一個 36 幀的間隔（`inter_block_gap_frames`），而鏈路上本來是每幀一個分片。

綠寶石（BPRE）在它的 `0xFF` 尾巴之前是 14,929,764 字節，3645 個 4 KB 扇區，且每一個都與火紅 Switch 鏡像同偏移的扇區不同，所以沒有扇區可以跳過。一條消息攜帶 1012 字節 token（1 KiB 鏈路緩衝減去 12 字節頭）：

| 編碼方式 | 流大小 | 消息數 | 解碼器 |
|---|---|---|---|
| 存檔傳輸用的遊程與字面量 | 11,667,649 字節 | 14,566 | GBA 側已有，已測試 |
| 不做過熵編碼的複製/字面量格式，對著整個火紅鏡像與綠寶石自身的輸出做匹配，字節對齊 token | 8,470,154 字節 | 8370 | 未實現 |
| LZMA2，64 KB 窗口 | 6,169,577 字節 | 6097 | 未實現 |
| LZMA2，不限窗口 | 5,747,728 字節 | 5680 | 未實現 |
| 以火紅鏡像為字典的 LZMA2 | 2,561,046 字節 | 2531 | 未實現 |

DEFLATE 的 32 KiB 窗口看不穿兩個 ROM 之間 15 MB 共用的庫與引擎代碼，所以在 `zlib` 下用火紅當字典幾乎沒用（6,991,630 字節，完全不用字典是 6,975,681 字節）：字典帶來的收益只對跟 ROM 一樣大的窗口成立。而解碼器的複雜度不必隨窗口增長：一個複製 token 可以不加額外成本地寫明任意 32 位源地址，所以不限窗口的匹配器所需的解碼器和存檔傳輸現有的那個一樣，都是分發加 memcpy，只多一種 token 類型。在火紅鏡像與綠寶石自身輸出上對著哈希鏈匹配器（6 個候選，5 字節鍵）實測，這種格式仍比 LZMA2 差約 3.3 MB：LZMA2 在窗口之外的大部分優勢來自它的區間編碼器把短匹配和字面量打包成幾分之一字節，這是字節對齊格式做不到的。要達到 LZMA2 的數字，GBA 側需要真正的熵編碼器，而不只是更大的窗口。`tools/rse/emerald_switch_build.py` 已經為這個目標帶著一套可用的 agbcc / arm-none-eabi 工具鏈，所以那個解碼器更適合從現成的小型 C 語言 LZMA 或 LZMA2 參考解碼器改造並交叉編譯，而不是從零手寫彙編；目前還沒有這樣的實現。

在板子上做一次正版機恢復，每秒約 150 字節 token，再加每扇區約 3.5 秒：19 個扇區花了 107 秒、6182 字節 token，27 個扇區花了 249 秒、27,421 字節 token，兩點擬合，未經第三次運行確認。按這個速率，整條流在存檔傳輸編碼下約需 22 小時，在無熵編碼格式下 16 小時，LZMA2 下 11 小時，用火紅當字典則 5 小時；3645 個扇區按每扇區 3.5 秒再給上述任一數字加上 3.5 小時——前提是每個扇區仍沿用恢復流程裡每扇區一次往返的確認。恢復現在每條確認最多發 62 條數據消息（見[恢復](frlg_gift.md#restore)），ROM 傳輸用的是同樣的批處理。目前測到的最長會話持續了 269 秒。

啟動會寫入 GBA 的 SoftReset 標誌並執行 `swi 0x00`：BIOS 清空 RAM 後跳到 `0x08000000` 的 ROM 復位向量，於是綠寶石自己的 `AgbMain` 從剛寫好的字節開始初始化。BIOS 軟復位在核內完成，不算一次應用啟動，所以對 ROM 副本的寫入能活過它。rom-reset-probe 負載（`asm/rom-reset-probe.s`）往 ROM 副本塊 0xF00（0x08F00000，在火紅的 `0xFF` 尾巴裡）寫了 `word[i] = 0x454D4552 + i`，執行 `swi 0x00`，重啟後第二次神秘禮物會話導出了 0x08F00000：16 個字全部原樣讀回（英文火紅，模擬主機，經 IP 主持端）。RomFS 的重載發生在應用啟動時而不是軟復位時，所以寫進去的 ROM 能挺過這次啟動，進入新遊戲。

### 實時時鐘

應用模擬一個卡帶 GPIO 埠和一個 S-3511 時鐘，並且只在啟動時載入的 ROM 不是火紅或葉綠時
才掛上它們。掛接鉤子（`main + 0x056DD8`，Sloop 組件虛表 `main + 0x1C3878` 的槽位 `+0x40`）
從組件頭部副本讀取遊戲代碼的第三個字母：`G` 或 `R` 跳過該埠，其他任何字母都會構建它。

| 內容 | 位置 |
|---|---|
| 頭部副本：`0xAC` 到組件 `+0x55`，`0xBC` 到 `+0x5D` | `main + 0x05593C` 到 `main + 0x055950` |
| 第三個字母的判斷，`0x47` 與 `0x52` | `main + 0x056DF4` |
| 僅覆蓋區域 `0x08` 安裝埠區域，ROM 指針、大小和掩碼從普通對象複製 | `main + 0x056E20` 到 `main + 0x056E64` |
| 區域虛表 | `main + 0x1C3978` |
| 讀 16 位：`0xC8` 使能、`0xC6` 方向、`0xC4` 數據，僅當使能為 1 時提供 | `main + 0x05610C` |
| 寫 16 位：同樣的三個偏移 | `main + 0x05620C` |
| 時鐘的串行協議：位 0 時鐘、位 1 數據、位 2 片選，命令前綴 `0x60` | `main + 0x0351CC` |
| 日期來源：`nn::time` 日曆，以 BCD 寫入時鐘寄存器 | `main + 0x05EB90`、`main + 0x034CA8` |

BIOS 軟復位在客戶機內運行，因此沒有主機代碼會查看新的頭部。用遊戲代碼 `BPEE` 構建並在
啟動時載入的綠寶石會得到埠；流式傳輸進 `BPRE` 會話的則不會。它的 GPIO 寫入於是變成普通
卡帶寫入，讀取返回 ROM 字節，因此 `SiiRtcProbe` 會按這些字節給出結果並成功，而
`RtcCheckInfo` 會標記日期（`month == 0` 為 `RTC_ERR_INVALID_MONTH` [rtc.c:174]），
`RTC_ERR_FLAG_MASK` 再把它變成電池耗盡的消息 [main_menu.c:717]。這些讀取尚未在調試器下
觀察過。啟動時載入、僅把頭部遊戲代碼改成 `BPRE` 的綠寶石，在模擬主機上會顯示電池耗盡消息，
全程沒有流參與。

日期只到達時鐘設備：`main + 0x05EB90` 有五個調用者，四個在設備內，一個在其設置中
（`main + 0x054A9C`）。`0x40` 到 `0x62` 之間沒有系統調用會調用它，因此流式 ROM 無法讀取
主機的時間。

構建為此保留了軟體時鐘（`src/rtc.c`，`REVISION >= 0xA`）。`RtcInit` 在啟用後讀取
`0x080000C8`：有埠時讀回 1，普通 ROM 讀到自己的 0。沒有埠時，原始日期是 2001 年 1 月
1 日加上存檔的遊戲時間，因此它存在於存檔中，不需要新欄位，並會隨舊存檔一起保留。一個遊戲
日等於 24 小時遊戲時間。時鐘在遊戲時間停止處停止，即 999:59:59，也就是 2001 年 2 月 11 日。
埠掛上時，構建照舊讀取應用的時鐘。

| 模擬主機上的綠寶石，啟動時載入 | 主菜單 |
|---|---|
| 遊戲代碼 `BPEE`，無軟體時鐘 | 無消息 |
| 遊戲代碼 `BPRE`，無軟體時鐘 | 電池耗盡消息 |
| 遊戲代碼 `BPRE`，軟體時鐘 | 無消息 |

在 unicorn 下，從構建的 ROM 調用 `RtcGetRawInfo` 在七個遊戲時間點都返回了預期日期，
`RtcCheckInfo` 每次都返回 0。此構建的流式傳輸尚未運行過。

## 尚未解決

- 應用是否模擬綠寶石讀取的 GPIO 實時時鐘：在啟動時載入的綠寶石主菜單不顯示電池提示，而流式傳輸進去的會顯示。
- 正版主機能否運行這個構建：目前只有模擬主機上的測量。
- 流式啟動之後的實時時鐘，以及綠寶石在繼續火紅存檔時會做什麼。
- 正版主機上經板子的傳輸流，以及那裡的節奏。
- 錯誤路徑所需的活動塊。在一次模擬流寫到第 2816 塊時出現鏈路錯誤，在錯誤畫面按 A 得到黑屏：回到標題的路徑位於已被覆蓋的塊上，所以被打斷的流只能從重啟應用開始。
- 為什麼模擬主機的鏈路在流式傳輸中途停了兩次（一次在 20 分鐘後，一次在 1 小時 49 分後），而幀率直到最後一秒都穩定。後一次停止時，主機自己的鏈路層在開啟一批的那條短消息之後 0.27 秒發出了 RFU 斷開幀（`0x44`），在此之前兩個方向都是滿速；究竟是什麼讓它放棄仍不清楚。
- 其餘十一版卡帶的活動塊。
- 持續數小時的會話能否穩定維持。
- 綠寶石往火紅存檔文件裡存過之後，火紅會怎麼處理它。
- 日版卡帶的構建。
