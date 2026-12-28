// Slufter3D - what a surface is made of
// Author: Jan de Kort
// Created: 2026-12-27
#pragma once

// A colour says how a surface looks from afar; its material says what it is made of, so that the page can
// give it the fine pattern of that material close by, and its shine. The numbers are those the page reads
// (docs/data/materials.json, tools/make_materials.py): add new ones at the end.
enum class Material
{
    Plain,      // paint, plaster, canvas, steel: no pattern
    Brick,      // courses of brick, bare or painted
    RoofTile,   // rows of pantiles
    Thatch,     // reed, running down the roof
    Boards,     // upright timber boards
    Slate,      // small slates, on the gables of the comfort bungalows
    Bark,       // of a pine
    Glass,      // mirrors the sky
    PaleBrick,  // the light brick of the comfort bungalows: lighter and more even than its colour says, pale mortar
    PaintedBrick, // brick under a coat of paint, joints and all: only its relief shows
    MixedBrick, // hand-formed brick of many tones, lighter and darker ones mixed, in grey mortar
    Planks,     // timber boards laid level, each lapping over the one below
    Asphalt,    // of a road: fine dark grain
    Pavers,     // of a road: small bricks laid in courses
    Shells      // of a path: crushed shells, pale, with coarse grain
};
