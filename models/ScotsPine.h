// Slufter3D - a Scots pine (Pinus sylvestris), the tree of the woods around the park
// Author: Jan de Kort
// Created: 2026-11-16
#pragma once

#include "Color.h"
#include "Math.h"
#include "Spray.h"

#include <vector>

class Mesh;

// Class ScotsPine
// A bare trunk, grey-brown below and orange-brown higher up, that leans a little and carries a flattened,
// blue-green crown high up. The crown is a handful of clumps of needles: a few around the trunk, each on a
// limb of its own, and one on top. A young tree is a bushy cone of two clumps; a low one is a shrub: one
// clump near the ground. A clump is a ball of sprays: ends of branches with their twigs and needles, each a
// flat card that the page lays a picture on (Spray.h), so that the sky shows between the needles.
// Height and width of the crown are those measured (data/trees.json); the rest follows from them.
class ScotsPine
{
public:
    ScotsPine();

    // Mutator
    // height: ground to top [m]; crownRadius [m]; no two trees are alike: turn [rad] sets which way it leans
    // and where its clumps stand. season: the colour the crown has in the aerial photograph, so that the trees
    // are of the same time of year as the ground: a crown that is green there keeps that green, one that is
    // not is drawn bare, in the colour of twigs; nullptr->the pine's own green.
    // Trunk and limbs go into the mesh, the sprays of the crown are added to sprays
    void build(Mesh& mesh, std::vector<Spray>& sprays, const Vec3& foot, double height, double crownRadius,
        double turn, const Color* season = nullptr) const;

private:
    // The trunk from under the ground to the given height, round, the upper end standing at lean
    void addTrunk(Mesh& mesh, const Vec3& foot, double radius, double top, const Vec3& lean, double turn,
        int sides) const;
    // A branch that carries a clump: a bar that gets thinner towards its end
    void addLimb(Mesh& mesh, const Vec3& from, const Vec3& to, double radius) const;
    // A clump of needles: sprays spread evenly all around its middle, each reaching out and a little up
    void addClump(std::vector<Spray>& sprays, const Vec3& center, double radius, double up, double down,
        double seed, const Color& color, bool bare) const;
    // A number from 0 to 1 that looks random but follows from the seed: the same tree on every run
    double scatter(double seed) const;

    int m_trunkSides;
    int m_shrubTrunkSides;
    int m_limbSides;
    double m_trunkRadius;     // at the foot, as a part of the height
    double m_trunkRadiusMin;  // [m]
    double m_taper;           // radius of the trunk under the crown, as a part of that at the foot
    double m_lean;            // the top of the trunk stands this far from above the foot, as a part of the height
    double m_barkChange;      // the bark turns orange at this part of the trunk
    double m_barkOver;        // over this part of the trunk below and above it
    double m_crownFrom;       // the crown of a tall tree starts at this part of its height
    double m_shrubHeight;     // lower than this is a shrub, with its crown near the ground [m]
    double m_tallFrom;        // from this height a tree has a crown of clumps on limbs [m]
    double m_threeFrom;       // from this crown radius there are three clumps around the trunk [m]
    double m_fourFrom;        // and from this one four [m]
    double m_clumpRadius;     // radius of a clump around the trunk, as a part of that of the crown
    double m_topRadius;       // and of the clump on top
    double m_topShift;        // how far the clump on top stands to the side, as a part of the crown radius
    double m_root;            // the trunk reaches this far into the ground, for trees on a slope [m]
    Color m_barkLow;          // old bark, near the ground
    Color m_bark;             // the thin, flaking bark higher up
    Color m_needles;
    Color m_needlesTop;       // the upper clump catches more light
    Color m_bare;             // a crown without leaves, from afar: twigs
    double m_green;           // a crown is green in the photograph when its green stands this far above its red and blue
    double m_season;          // how far the needles lean to the colour of the crown in the photograph
    double m_seasonShade;     // that colour is of a sunlit crown; its surface is this much darker
    double m_seasonTop;       // and the upper clump this much lighter than the others
    double m_sprays;          // sprays of a clump with a radius of 0 [-]
    double m_spraysPerMeter;  // and this many more for every metre of its radius
    int m_spraysMin;
    int m_spraysMax;
    double m_sprayFrom;       // a spray leaves its branch at this part of the way from the middle of the clump
    double m_sprayLength;     // length of a spray, as a part of the radius of the clump
    double m_sprayLengthMin;  // [m]
    double m_sprayLengthMax;  // [m]
    double m_sprayWidth;      // width of a spray, as a part of its length
    double m_sprayRise;       // how far a spray points up, as a part of how far it points out
    double m_sprayUnder;      // the sprays on the underside of a clump are this much darker
    double m_sprayTint;       // no two sprays have the same colour: this far lighter or darker
    double m_bareFrom;        // a crown this green or less in the photograph, from 0 to 1, is bare
};
