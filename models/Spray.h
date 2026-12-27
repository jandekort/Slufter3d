// Slufter3D - a spray: the end of a branch with its twigs and needles, drawn as a flat card with a picture on it
// Author: Jan de Kort
// Created: 2026-12-27
#pragma once

// Struct Spray
// The crown of a tree is made of these. A spray is a flat card that stands on its base, where its twig leaves
// the branch, and reaches along to its tip; the page lays the picture of a spray on it (tools/make_sprays.py)
// and leaves out what lies between the needles. Sixteen floats, as the page reads them.
struct Spray
{
    float x, y, z;          // the base: the middle of the lower edge of the card [m]
    float ax, ay, az;       // along: from the base to the tip [m]
    float sx, sy, sz;       // across: from the middle of the card to its side edge [m]
    float nx, ny, nz;       // the way the crown faces here, for the light; not that of the card
    float r, g, b;          // colour of the needles, or of the twigs of a bare spray
    float kind;             // 0->a pine in needle, 1->bare, 2->a shrub in leaf
};
