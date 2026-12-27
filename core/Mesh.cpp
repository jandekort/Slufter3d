// Slufter - triangle soup, ready to upload as a vertex buffer
// Author: Jan de Kort
// Created: 2026-11-15
#include "Mesh.h"

#include <algorithm>
#include <cmath>

Mesh::Mesh()
    :
    m_vertices()
{
}

void Mesh::addVertex(const Vec3& p, const Color& color, const Vec3& normal)
{
    // A triangle is of the material of its first corner
    if (m_vertices.size() % 3 == 0 && (m_runs.empty() || m_runs.back().material != (std::uint32_t) color.material))
    {
        MaterialRun run;
        run.first = (std::uint32_t) m_vertices.size();
        run.material = (std::uint32_t) color.material;
        m_runs.push_back(run);
    }
    Vertex vertex;
    vertex.x = (float) p.x;
    vertex.y = (float) p.y;
    vertex.z = (float) p.z;
    vertex.r = color.r;
    vertex.g = color.g;
    vertex.b = color.b;
    packNormal(normal, vertex.nu, vertex.nv);
    m_vertices.push_back(vertex);
}

// The normal is laid on the octahedron |x| + |y| + |z| = 1 and seen from above: the upper half fills a diamond,
// and the four corners of the lower half are folded outwards into the corners of the square around it
void Mesh::packNormal(const Vec3& normal, std::uint16_t& nu, std::uint16_t& nv)
{
    const double sum = std::fabs(normal.x) + std::fabs(normal.y) + std::fabs(normal.z);
    double u = sum > 0.0 ? normal.x / sum : 0.0;
    double v = sum > 0.0 ? normal.z / sum : 0.0;
    if (sum > 0.0 && normal.y < 0.0)
    {
        const double foldedU = (1.0 - std::fabs(v)) * (u >= 0.0 ? 1.0 : -1.0);
        const double foldedV = (1.0 - std::fabs(u)) * (v >= 0.0 ? 1.0 : -1.0);
        u = foldedU;
        v = foldedV;
    }
    nu = (std::uint16_t) std::lround(clamp(0.5 * u + 0.5, 0.0, 1.0) * 65535.0);
    nv = (std::uint16_t) std::lround(clamp(0.5 * v + 0.5, 0.0, 1.0) * 65535.0);
}

Vec3 Mesh::normalOf(const Vertex& vertex)
{
    const double u = (double) vertex.nu / 65535.0 * 2.0 - 1.0;
    const double v = (double) vertex.nv / 65535.0 * 2.0 - 1.0;
    const double y = 1.0 - std::fabs(u) - std::fabs(v);
    const double fold = std::max(-y, 0.0);
    return normalize(Vec3(u + (u >= 0.0 ? -fold : fold), y, v + (v >= 0.0 ? -fold : fold)));
}

void Mesh::addTriangle(const Vec3& a, const Vec3& b, const Vec3& c, const Color& color, const Vec3& outward)
{
    Vec3 normal = normalize(cross(b - a, c - a), outward);
    if (dot(normal, outward) < 0.0)
    {
        normal = -normal;
    }
    addVertex(a, color, normal);
    addVertex(b, color, normal);
    addVertex(c, color, normal);
}

void Mesh::addQuad(const Vec3& a, const Vec3& b, const Vec3& c, const Vec3& d, const Color& color, const Vec3& outward)
{
    addTriangle(a, b, c, color, outward);
    addTriangle(a, c, d, color, outward);
}

void Mesh::addBox(const Vec3& center, const Vec3& axisX, const Vec3& axisY, const Vec3& axisZ,
    const Vec3& halfSize, const Color& color)
{
    const Vec3 x = axisX * halfSize.x;
    const Vec3 y = axisY * halfSize.y;
    const Vec3 z = axisZ * halfSize.z;
    addQuad(center + x - y - z, center + x + y - z, center + x + y + z, center + x - y + z, color, axisX);
    addQuad(center - x - y - z, center - x + y - z, center - x + y + z, center - x - y + z, color, -axisX);
    addQuad(center + y - x - z, center + y + x - z, center + y + x + z, center + y - x + z, color, axisY);
    addQuad(center - y - x - z, center - y + x - z, center - y + x + z, center - y - x + z, color, -axisY);
    addQuad(center + z - x - y, center + z + x - y, center + z + x + y, center + z - x + y, color, axisZ);
    addQuad(center - z - x - y, center - z + x - y, center - z + x + y, center - z - x + y, color, -axisZ);
}

void Mesh::addBeam(const Vec3& from, const Vec3& to, double halfThickness, const Color& color)
{
    const Vec3 along = normalize(to - from);
    const Vec3 reference = std::fabs(along.y) < 0.9 ? Vec3(0.0, 1.0, 0.0) : Vec3(1.0, 0.0, 0.0);
    const Vec3 side = normalize(cross(along, reference));
    const Vec3 other = cross(side, along);
    addBox((from + to) * 0.5, side, along, other, Vec3(halfThickness, 0.5 * length(to - from), halfThickness), color);
}

void Mesh::addFlatTriangle(const Vec3& a, const Vec3& b, const Vec3& c, const Color& ca, const Color& cb, const Color& cc)
{
    const Vec3 up(0.0, 1.0, 0.0);
    addVertex(a, ca, up);
    addVertex(b, cb, up);
    addVertex(c, cc, up);
}

void Mesh::addSmoothTriangle(const Vec3& a, const Vec3& b, const Vec3& c, const Color& ca, const Color& cb, const Color& cc,
    const Vec3& na, const Vec3& nb, const Vec3& nc)
{
    addVertex(a, ca, na);
    addVertex(b, cb, nb);
    addVertex(c, cc, nc);
}
