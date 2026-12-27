// Slufter3D - a shrub of the dunes: sea buckthorn, elder, creeping willow, rose
// Author: Jan de Kort
// Created: 2026-12-27
#include "Shrub.h"

#include "Mesh.h"

#include <algorithm>
#include <cmath>

namespace
{
    const double fullTurn = 6.283185307179586;
    const double goldenAngle = 2.399963229728653;

    Vec3 around(double angle)
    {
        return Vec3(std::cos(angle), 0.0, std::sin(angle));
    }
}

// Class Shrub
Shrub::Shrub()
    :
    m_stems(4)
    , m_stemRadius(0.035)
    , m_stemReach(0.45)
    , m_stemTop(0.55)
    , m_sprays(8.0)
    , m_spraysPerMeter(5.0)
    , m_spraysMin(9)
    , m_spraysMax(20)
    , m_lowest(-0.15)
    , m_sprayFrom(0.3)
    , m_sprayLength(0.75)
    , m_sprayLengthMin(0.5)
    , m_sprayLengthMax(1.5)
    , m_sprayWidth(1.0)
    , m_sprayTint(0.14)
    , m_sprayUnder(0.75)
    , m_green(0.06)
    , m_bareFrom(0.2)
    , m_season(0.8)
    , m_stem(0.36f, 0.31f, 0.25f, Material::Bark)
    , m_leaves(0.27f, 0.39f, 0.21f)
    , m_bare(0.42f, 0.37f, 0.31f)
{
}

void Shrub::build(Mesh& mesh, std::vector<Spray>& sprays, const Vec3& foot, double height, double radius, double turn,
    const Color* season /* = nullptr */) const
{
    Color leaves = m_leaves;
    bool bare = false;
    if (season != nullptr)
    {
        // Green enough to be in leaf: all at m_green, not at all when no greener than grey
        const double mean = ((double) season->r + season->g + season->b) / 3.0;
        const double greener = mean > 0.0 ? ((double) season->g - 0.5 * ((double) season->r + season->b)) / mean : 0.0;
        bare = greener / m_green <= m_bareFrom;
        leaves = bare ? m_bare : m_leaves.mixed(*season, (float) (m_season * clamp(greener / m_green, 0.0, 1.0)));
    }

    { // Stems: from one spot on the ground, fanning out
        for (int k = 0; k < m_stems; ++k)
        {
            const double angle = turn + fullTurn * ((double) k + 0.6 * scatter(turn + 7.0 * (double) k)) / (double) m_stems;
            const Vec3 top = foot + around(angle) * (m_stemReach * radius) + Vec3(0.0, m_stemTop * height, 0.0);
            mesh.addBeam(foot + Vec3(0.0, -0.1, 0.0), top, m_stemRadius, m_stem);
        }
    }

    { // The dome: sprays spread evenly over it, from its top down to just below level, each pointing out and up
        const int count = std::clamp((int) (m_sprays + m_spraysPerMeter * radius), m_spraysMin, m_spraysMax);
        const double sprayLength = clamp(m_sprayLength * std::max(radius, height), m_sprayLengthMin, m_sprayLengthMax);
        for (int k = 0; k < count; ++k)
        {
            const double own = turn + 31.0 * (double) (k + 1);
            const double high = 1.0 - (1.0 - m_lowest) * ((double) k + 0.5) / (double) count;
            const double wide = std::sqrt(1.0 - high * high);
            const double angle = turn + goldenAngle * (double) k + 0.6 * (scatter(own) - 0.5);
            const Vec3 out = around(angle) * wide + Vec3(0.0, high, 0.0);
            const double reach = sprayLength * (0.8 + 0.4 * scatter(own + 1.0));
            // The tip of the spray lies on the dome, or as near to it as the middle of the shrub allows
            const Vec3 tip = foot + Vec3(out.x * radius, std::max(0.25, out.y * height), out.z * radius);
            const Vec3 middle = foot + Vec3(0.0, m_stemTop * height * 0.6, 0.0);
            const Vec3 toward = tip - middle;
            const double far = length(toward);
            const Vec3 along = (far > 1.0e-6 ? toward * (1.0 / far) : Vec3(0.0, 1.0, 0.0)) * std::min(reach, std::max(far, m_sprayLengthMin));
            const Vec3 base = tip - along;
            const Vec3 reference = std::fabs(normalize(along).y) < 0.95 ? Vec3(0.0, 1.0, 0.0) : Vec3(1.0, 0.0, 0.0);
            const Vec3 level = normalize(cross(reference, along));
            const Vec3 steep = normalize(cross(along, level));
            // Some cards lie flat, some stand: seen from any side the dome is closed
            const double roll = fullTurn * 0.5 * (scatter(own + 2.0) - 0.5);
            const Vec3 across = (level * std::cos(roll) + steep * std::sin(roll)) * (0.5 * m_sprayWidth * length(along));
            const Vec3 facing = normalize(out + Vec3(0.0, 0.5, 0.0));
            const Color tint = leaves.scaled((float) (mix(m_sprayUnder, 1.0, clamp(high + 0.5, 0.0, 1.0))
                * (1.0 + m_sprayTint * (2.0 * scatter(own + 3.0) - 1.0))));

            Spray spray;
            spray.x = (float) base.x;       spray.y = (float) base.y;       spray.z = (float) base.z;
            spray.ax = (float) along.x;     spray.ay = (float) along.y;     spray.az = (float) along.z;
            spray.sx = (float) across.x;    spray.sy = (float) across.y;    spray.sz = (float) across.z;
            spray.nx = (float) facing.x;    spray.ny = (float) facing.y;    spray.nz = (float) facing.z;
            spray.r = tint.r;               spray.g = tint.g;               spray.b = tint.b;
            spray.kind = bare ? 1.0f : 2.0f;
            sprays.push_back(spray);
        }
    }
}

double Shrub::scatter(double seed) const
{
    const double value = std::sin(seed * 12.9898) * 43758.5453;
    return value - std::floor(value);
}
