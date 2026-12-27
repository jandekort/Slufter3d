// Slufter - triangle soup, ready to upload as a vertex buffer
// Author: Jan de Kort
// Created: 2026-11-15
#pragma once

#include "Color.h"
#include "Math.h"

#include <cstddef>
#include <cstdint>
#include <vector>

// Struct Vertex: a corner of a triangle, as the page reads it: 28 bytes
struct Vertex
{
    float x = 0.0f;         // [m]
    float y = 0.0f;
    float z = 0.0f;
    float r = 0.0f;         // the colour of the surface, without light
    float g = 0.0f;
    float b = 0.0f;
    std::uint16_t nu = 0;   // the way the surface faces, folded into two numbers: see Mesh::packNormal
    std::uint16_t nv = 0;
};

// Struct MaterialRun: from this vertex on, until the next run, the triangles are of this material
struct MaterialRun
{
    std::uint32_t first = 0;
    std::uint32_t material = 0;     // a Material
};

// Class Mesh
// A triangle is three vertices in a row. The mesh holds no light: the page lights it, with the sun and the sky,
// and blends colour and normal of a triangle's corners across it. A world is millions of vertices, so a vertex
// is kept small: its normal takes four bytes instead of twelve, and what a triangle is made of is not in its
// vertices but in a short list of runs, since a wall or a roof is many triangles of one material in a row. A
// triangle is of the material of the colour of its first corner.
class Mesh
{
public:
    Mesh();

    // Mutator
    void clear() { m_vertices.clear(); m_runs.clear(); }
    // The face looks the way outward points to
    void addTriangle(const Vec3& a, const Vec3& b, const Vec3& c, const Color& color, const Vec3& outward);
    void addQuad(const Vec3& a, const Vec3& b, const Vec3& c, const Vec3& d, const Color& color, const Vec3& outward);
    void addBox(const Vec3& center, const Vec3& axisX, const Vec3& axisY, const Vec3& axisZ,
        const Vec3& halfSize, const Color& color);
    // A square bar from one end to the other
    void addBeam(const Vec3& from, const Vec3& to, double halfThickness, const Color& color);
    // A colour per corner, and lit as if level whatever its slope: water, and paving whose slight slopes must
    // not show
    void addFlatTriangle(const Vec3& a, const Vec3& b, const Vec3& c, const Color& ca, const Color& cb, const Color& cc);
    // A colour and a normal per corner: a piece of a curved surface, such as the ground
    void addSmoothTriangle(const Vec3& a, const Vec3& b, const Vec3& c, const Color& ca, const Color& cb, const Color& cc,
        const Vec3& na, const Vec3& nb, const Vec3& nc);

    // Accessor
    const Vertex* data() const { return m_vertices.data(); }
    size_t vertexCount() const { return m_vertices.size(); }
    static size_t bytesPerVertex() { return sizeof(Vertex); }
    const std::vector<MaterialRun>& getRuns() const { return m_runs; }
    // A unit normal as two numbers of 16 bits: the sphere folded onto a square (an octahedral map), exact to
    // about 0.00005. The page unfolds it the same way.
    static void packNormal(const Vec3& normal, std::uint16_t& nu, std::uint16_t& nv);
    static Vec3 normalOf(const Vertex& vertex);

private:
    void addVertex(const Vec3& p, const Color& color, const Vec3& normal);

    std::vector<Vertex> m_vertices;
    std::vector<MaterialRun> m_runs;
};
