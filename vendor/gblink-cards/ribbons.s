@ Gift Ribbons. `give_ribbons` gives every party Pokémon that is not an Egg the
@ ribbons a FireRed/LeafGreen Pokémon may legally wear in PKHeX's checks for the
@ Switch release (the Virtual Console era): the Champion, Artist and Effort
@ ribbons. The contest ribbons and the Earth ribbon need the GBA-era games and
@ are refused on this release, and the gift ribbons (Marine to World: the three
@ Champion ribbons, Country, National and World) are only legal on the event
@ encounters that gave them out, so an ordinary Pokémon is refused them.
@
@ It also names each gift ribbon that has no caption yet in SaveBlock1's
@ giftRibbons, which the summary screen reads its caption from; a caption from
@ a real event stays.
@
@ Parameters (--defsym): SB1_PTR, PARTY, GIFT_RIBBONS (its offset in
@ SaveBlock1), SET_MON_DATA.

    .syntax unified
    .thumb
    .text
    .align 2

    .equ GIFT_RIBBON_COUNT, 7
    .equ RIBBON_CHAMPION_RIBBON, 67
    .equ RIBBON_ARTIST_RIBBON, 70
    .equ RIBBON_EFFORT_RIBBON, 71

    .include "mons.inc"

give_ribbons:
    push {r4, r5, r6, lr}
    sub sp, #4
    ldr r4, p_sb1_ptr
    ldr r4, [r4]
    ldr r0, p_gift_ribbons
    adds r4, r4, r0
    adr r5, captions
    movs r6, #0
1:  ldrb r0, [r4, r6]
    cmp r0, #0
    bne 2f
    ldrb r0, [r5, r6]
    strb r0, [r4, r6]
2:  adds r6, #1
    cmp r6, #GIFT_RIBBON_COUNT
    bne 1b
    ldr r4, p_party
    movs r5, #PARTY_SIZE
3:  ldrb r0, [r4, #MON_FLAGS]
    lsls r0, r0, #29
    lsrs r0, r0, #29
    cmp r0, #A_POKEMON
    bne 5f
    adr r6, ribbon_table
4:  ldrb r1, [r6]
    cmp r1, #0xFF
    beq 5f
    ldrb r0, [r6, #1]
    str r0, [sp]
    adds r6, #2
    movs r0, r4
    mov r2, sp
    ldr r3, p_set_mon_data
    bl call_r3
    b 4b
5:  adds r4, #MON_SIZE
    subs r5, #1
    bne 3b
    add sp, #4
    pop {r4, r5, r6, pc}

call_r3:
    bx r3

    .align 2
p_sb1_ptr:      .word SB1_PTR
p_gift_ribbons: .word GIFT_RIBBONS
p_party:        .word PARTY
p_set_mon_data: .word SET_MON_DATA
@ MON_DATA field, value: the ribbons a Switch FireRed/LeafGreen Pokémon may hold.
ribbon_table:   .byte RIBBON_CHAMPION_RIBBON, 1
                .byte RIBBON_ARTIST_RIBBON, 1
                .byte RIBBON_EFFORT_RIBBON, 1
                .byte 0xFF, 0
    .align 2
@ gGiftRibbonDescriptionPointers entries (from 1): Summer Holidays, Evergreen,
@ Special Holiday, Lots of Friends, Hard Worker, Full of Energy, and "A
@ commemorative RIBBON for a loved POKéMON."
captions:       .byte 55, 58, 59, 61, 60, 62, 63
    .align 2
