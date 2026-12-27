// Slufter3D - a Scots pine (Pinus sylvestris), the tree of the woods around the park
// Author: Jan de Kort
// Created: 2026-11-16
#include "ScotsPine.h"

#include "Mesh.h"

#include <algorithm>
#include <cmath>
#include <vector>

namespace
{
    const double fullTurn = 6.283185307179586;

    Vec3 around(double angle)
    {
        return Vec3(std::cos(angle), 0.0, std::sin(angle));
    }
}

// Class ScotsPine
ScotsPine::ScotsPine()
    :
    m_trunkSides(7)
    , m_shrubTrunkSides(5)
    , m_limbSides(4)
    , m_trunkRadius(0.022)
    , m_trunkRadiusMin(0.06)
    , m_taper(0.55)
    , m_lean(0.035)
    , m_barkChange(0.45)
    , m_barkOver(0.12)
    , m_crownFrom(0.55)
    , m_shrubHeight(3.0)
    , m_tallFrom(6.0)
    , m_threeFrom(2.5)
    , m_fourFrom(4.0)
    , m_clumpRadius(0.56)
    , m_topRadius(0.62)
    , m_topShift(0.18)
    , m_root(0.5)
    , m_barkLow(0.40f, 0.31f, 0.26f, Material::Bark)
    , m_bark(0.55f, 0.36f, 0.24f, Material::Bark)
    , m_needles(0.19f, 0.32f, 0.24f)
    , m_needlesTop(0.24f, 0.38f, 0.27f)
    , m_bare(0.42f, 0.37f, 0.31f)
    , m_green(0.06)
    , m_season(0.8)
    , m_seasonShade(0.85)
    , m_seasonTop(1.15)
    , m_sprays(7.0)
    , m_spraysPerMeter(4.0)
    , m_spraysMin(9)
    , m_spraysMax(18)
    , m_sprayFrom(0.3)
    , m_sprayLength(0.95)
    , m_sprayLengthMin(0.7)
    , m_sprayLengthMax(2.2)
    , m_sprayWidth(0.95)
    , m_sprayRise(0.3)
    , m_sprayUnder(0.75)
    , m_sprayTint(0.14)
    , m_bareFrom(0.2)
{
}

void ScotsPine::build(Mesh& mesh, std::vector<Spray>& sprays, const Vec3& foot, double height, double crownRadius,
    double turn, const Color* season /* = nullptr */) const
{
    const double trunkRadius = std::max(m_trunkRadiusMin, m_trunkRadius * height);
    // The needles of this tree: the pine's own, or leaning to what the photograph shows of its crown
    Color needles = m_needles;
    Color needlesTop = m_needlesTop;
    bool bare = false;
    if (season != nullptr)
    {
        // Green enough to be in leaf or in needle: all at m_green, not at all when no greener than grey
        const double mean = ((double) season->r + season->g + season->b) / 3.0;
        const double greener = mean > 0.0 ? ((double) season->g - 0.5 * ((double) season->r + season->b)) / mean : 0.0;
        const Color crown = m_bare.mixed(season->scaled((float) m_seasonShade), (float) clamp(greener / m_green, 0.0, 1.0));
        bare = greener / m_green <= m_bareFrom;
        needles = m_needles.mixed(crown, (float) m_season);
        needlesTop = m_needlesTop.mixed(crown.scaled((float) m_seasonTop), (float) m_season);
    }

    if (height < m_shrubHeight)
    { // Shrub: one clump near the ground
        const double crownBase = 0.25 * height;
        const double crownHeight = height - crownBase;
        addTrunk(mesh, foot, trunkRadius, crownBase + 0.3 * crownHeight, Vec3(0.0, 0.0, 0.0), turn,
            m_shrubTrunkSides);
        addClump(sprays, foot + Vec3(0.0, crownBase + 0.4 * crownHeight, 0.0), crownRadius, 0.6 * crownHeight,
            0.4 * crownHeight, turn, needles, bare);
        return;
    }

    const Vec3 lean = around(turn + 2.0) * (m_lean * height * (0.4 + scatter(turn)));

    if (height < m_tallFrom)
    { // Young tree: a bushy cone, wide below and a smaller clump on top
        const double crownBase = 0.3 * height;
        const double crownHeight = height - crownBase;
        addTrunk(mesh, foot, trunkRadius, crownBase + 0.5 * crownHeight, lean, turn, m_trunkSides);
        const Vec3 axis = foot + lean;
        addClump(sprays, axis + Vec3(0.0, crownBase + 0.3 * crownHeight, 0.0), crownRadius, 0.4 * crownHeight,
            0.3 * crownHeight, turn + 1.0, needles, bare);
        addClump(sprays, axis + Vec3(0.0, crownBase + 0.66 * crownHeight, 0.0), 0.6 * crownRadius, 0.34 * crownHeight,
            0.2 * crownHeight, turn + 2.0, needlesTop, bare);
        return;
    }

    // Tall tree: clumps around the trunk, each on a limb, and one on top
    const double crownBase = m_crownFrom * height;
    const double crownHeight = height - crownBase;
    const double trunkTop = crownBase + 0.5 * crownHeight;
    addTrunk(mesh, foot, trunkRadius, trunkTop, lean, turn, m_trunkSides);
    const Vec3 axis = foot + lean;

    const int clumps = crownRadius < m_threeFrom ? 2 : (crownRadius < m_fourFrom ? 3 : 4);
    const double radius = m_clumpRadius * crownRadius;
    for (int k = 0; k < clumps; ++k)
    {
        const double seed = turn + 7.0 * (double) (k + 1);
        const double angle = turn + fullTurn * ((double) k + 0.5 * (scatter(seed) - 0.5)) / (double) clumps;
        const double out = crownRadius - radius * (1.0 + 0.2 * scatter(seed + 1.0));
        const double level = crownBase + (0.22 + 0.2 * scatter(seed + 2.0)) * crownHeight;
        const Vec3 center = axis + around(angle) * out + Vec3(0.0, level, 0.0);
        const double size = radius * (0.9 + 0.2 * scatter(seed + 3.0));
        // The limb leaves the trunk under the crown and ends inside its clump
        const double fork = crownBase - (0.05 + 0.2 * scatter(seed + 4.0)) * crownHeight;
        addLimb(mesh, foot + lean * (fork / trunkTop) + Vec3(0.0, fork, 0.0), center, m_taper * trunkRadius);
        addClump(sprays, center, size, 0.3 * crownHeight, 0.2 * crownHeight, seed,
            needles.mixed(needlesTop, (float) (0.5 * scatter(seed + 5.0))), bare);
    }
    { // The clump on top: a little to one side, up to the top of the tree
        const double shift = m_topShift * crownRadius;
        const Vec3 center = axis + around(turn) * shift + Vec3(0.0, crownBase + 0.62 * crownHeight, 0.0);
        addClump(sprays, center, m_topRadius * crownRadius, 0.38 * crownHeight, 0.24 * crownHeight, turn + 3.0,
            needlesTop, bare);
    }
}

void ScotsPine::addTrunk(Mesh& mesh, const Vec3& foot, double radius, double top, const Vec3& lean, double turn,
    int sides) const
{
    // A tree does not lean in a straight line: most of the bend is in the upper part. The old bark near the
    // ground turns into the thin orange bark over a part of the trunk, not at one height
    const int rings = 4;
    const double levels[rings] = { -m_root, (m_barkChange - m_barkOver) * top, (m_barkChange + m_barkOver) * top, top };
    const double shifts[rings] = { 0.0, 0.15, 0.45, 1.0 };
    const double thin[rings] = { 0.0, 0.4, 0.7, 1.0 };
    const Color colors[rings] = { m_barkLow, m_barkLow, m_bark, m_bark };
    for (int part = 0; part + 1 < rings; ++part)
    {
        const Vec3 low = foot + lean * shifts[part] + Vec3(0.0, levels[part], 0.0);
        const Vec3 high = foot + lean * shifts[part + 1] + Vec3(0.0, levels[part + 1], 0.0);
        const double lowRadius = mix(radius, m_taper * radius, thin[part]);
        const double highRadius = mix(radius, m_taper * radius, thin[part + 1]);
        for (int k = 0; k < sides; ++k)
        {
            // Round, not a prism: every corner faces straight out
            const Vec3 d0 = around(turn + fullTurn * (double) k / (double) sides);
            const Vec3 d1 = around(turn + fullTurn * (double) (k + 1) / (double) sides);
            const Vec3 a = low + d0 * lowRadius;
            const Vec3 b = low + d1 * lowRadius;
            const Vec3 c = high + d1 * highRadius;
            const Vec3 d = high + d0 * highRadius;
            mesh.addSmoothTriangle(a, b, c, colors[part], colors[part], colors[part + 1], d0, d1, d1);
            mesh.addSmoothTriangle(a, c, d, colors[part], colors[part + 1], colors[part + 1], d0, d1, d0);
        }
    }
}

void ScotsPine::addLimb(Mesh& mesh, const Vec3& from, const Vec3& to, double radius) const
{
    const Vec3 along = normalize(to - from);
    const Vec3 reference = std::fabs(along.y) < 0.9 ? Vec3(0.0, 1.0, 0.0) : Vec3(1.0, 0.0, 0.0);
    const Vec3 side = normalize(cross(along, reference));
    const Vec3 other = cross(side, along);
    for (int k = 0; k < m_limbSides; ++k)
    {
        const double a0 = fullTurn * (double) k / (double) m_limbSides;
        const double a1 = fullTurn * (double) (k + 1) / (double) m_limbSides;
        const Vec3 d0 = side * std::cos(a0) + other * std::sin(a0);
        const Vec3 d1 = side * std::cos(a1) + other * std::sin(a1);
        const Vec3 a = from + d0 * (0.6 * radius);
        const Vec3 b = from + d1 * (0.6 * radius);
        const Vec3 c = to + d1 * (0.3 * radius);
        const Vec3 d = to + d0 * (0.3 * radius);
        mesh.addSmoothTriangle(a, b, c, m_bark, m_bark, m_bark, d0, d1, d1);
        mesh.addSmoothTriangle(a, c, d, m_bark, m_bark, m_bark, d0, d1, d0);
    }
}

void ScotsPine::addClump(std::vector<Spray>& sprays, const Vec3& center, double radius, double up, double down,
    double seed, const Color& color, bool bare) const
{
    const int count = std::clamp((int) (m_sprays + m_spraysPerMeter * radius), m_spraysMin, m_spraysMax);
    const double goldenAngle = 2.399963229728653;
    for (int k = 0; k < count; ++k)
    {
        const double own = seed + 23.0 * (double) (k + 1);
        // Evenly over a ball, from its top to its underside, then every spray a little off its place
        const double high = 1.0 - 2.0 * ((double) k + 0.5) / (double) count;
        const double wide = std::sqrt(1.0 - high * high);
        const double angle = seed + goldenAngle * (double) k + 0.6 * (scatter(own) - 0.5);
        const Vec3 out = around(angle) * wide + Vec3(0.0, high, 0.0);
        // The ball is as wide and as high as the clump
        const Vec3 place = Vec3(out.x * radius, out.y * (high > 0.0 ? up : down), out.z * radius);
        const Vec3 along = normalize(Vec3(out.x, out.y + m_sprayRise * wide, out.z))
            * (clamp(m_sprayLength * radius, m_sprayLengthMin, m_sprayLengthMax) * (0.8 + 0.4 * scatter(own + 1.0)));
        // A card can stand any way around its twig, but one seen from its edge shows nothing: most lie flat
        const double roll = fullTurn * 0.5 * (scatter(own + 2.0) - 0.5);
        const Vec3 reference = std::fabs(out.y) < 0.95 ? Vec3(0.0, 1.0, 0.0) : Vec3(1.0, 0.0, 0.0);
        const Vec3 level = normalize(cross(reference, along));
        const Vec3 steep = normalize(cross(along, level));
        const Vec3 across = (level * std::cos(roll) + steep * std::sin(roll)) * (0.5 * m_sprayWidth * length(along));
        const Vec3 base = center + place * m_sprayFrom;
        const Vec3 facing = normalize(out + Vec3(0.0, 0.5, 0.0));
        const Color tint = color.scaled((float) ((high < 0.0 ? mix(1.0, m_sprayUnder, -high) : 1.0)
            * (1.0 + m_sprayTint * (2.0 * scatter(own + 3.0) - 1.0))));

        Spray spray;
        spray.x = (float) base.x;       spray.y = (float) base.y;       spray.z = (float) base.z;
        spray.ax = (float) along.x;     spray.ay = (float) along.y;     spray.az = (float) along.z;
        spray.sx = (float) across.x;    spray.sy = (float) across.y;    spray.sz = (float) across.z;
        spray.nx = (float) facing.x;    spray.ny = (float) facing.y;    spray.nz = (float) facing.z;
        spray.r = tint.r;               spray.g = tint.g;               spray.b = tint.b;
        spray.kind = bare ? 1.0f : 0.0f;
        sprays.push_back(spray);
    }
}

double ScotsPine::scatter(double seed) const
{
    const double value = std::sin(seed * 12.9898) * 43758.5453;
    return value - std::floor(value);
}
