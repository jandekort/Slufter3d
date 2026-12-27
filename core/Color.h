// Slufter - an RGB colour, and the material that has it
// Author: Jan de Kort
// Created: 2026-11-15
#pragma once

#include "Material.h"

// Struct Color
struct Color
{
    float r = 1.0f;
    float g = 1.0f;
    float b = 1.0f;
    Material material = Material::Plain;    // what the surface is made of; a lighter or mixed colour keeps it

    Color() = default;
    Color(float r, float g, float b, Material material = Material::Plain)
        :
        r(r)
        , g(g)
        , b(b)
        , material(material)
    {
    }

    Color scaled(float s) const { return Color(r*s, g*s, b*s, material); }
    Color mixed(const Color& c, float t) const { return Color(r + (c.r - r)*t, g + (c.g - g)*t, b + (c.b - b)*t, material); }
};
