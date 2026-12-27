// Slufter3D - a shrub of the dunes: sea buckthorn, elder, creeping willow, rose
// Author: Jan de Kort
// Created: 2026-12-27
#pragma once

#include "Color.h"
#include "Math.h"
#include "Spray.h"

#include <vector>

class Mesh;

// Class Shrub
// What grows lower than a tree in the dunes: no trunk but a handful of stems that fan out from the ground,
// and a dome of leaves as wide as it is high or wider, down to the ground. The dome is made of sprays
// (Spray.h): ends of twigs in leaf, which the page draws as cards with a picture. Which kind of shrub it is
// the data does not say, so this is one shape for all of them.
class Shrub
{
public:
    Shrub();

    // Adds a shrub that stands at foot: height from the ground to its top and the radius of its dome [m];
    // turn [rad] sets how it differs from its neighbours. season: the colour of its crown in an aerial
    // photograph: one that is green keeps its leaves, in that green; one that is not is drawn bare, as twigs;
    // nullptr->in leaf, in its own green.
    // The stems go into the mesh, the sprays of the dome are added to sprays
    void build(Mesh& mesh, std::vector<Spray>& sprays, const Vec3& foot, double height, double radius, double turn,
        const Color* season = nullptr) const;

private:
    // A number from 0 to 1 that looks random and is the same for the same seed
    double scatter(double seed) const;

    int m_stems;
    double m_stemRadius;        // at the ground [m]
    double m_stemReach;         // a stem ends at this part of the radius from the middle
    double m_stemTop;           // and at this part of the height
    double m_sprays;            // sprays of a shrub with a radius of 0 [-]
    double m_spraysPerMeter;    // and this many more for every metre of its radius
    int m_spraysMin;
    int m_spraysMax;
    double m_lowest;            // the lowest sprays point this far below level, as the sine of the angle
    double m_sprayFrom;         // a spray leaves its stem at this part of the way from the middle to the dome
    double m_sprayLength;       // length of a spray, as a part of the larger of the radius and the height
    double m_sprayLengthMin;    // [m]
    double m_sprayLengthMax;    // [m]
    double m_sprayWidth;        // width of a spray, as a part of its length
    double m_sprayTint;         // no two sprays have the same colour: this far lighter or darker
    double m_sprayUnder;        // the lowest sprays are this much darker
    double m_green;             // a crown this much greener than grey in the photograph is fully in leaf
    double m_bareFrom;          // a crown this green or less, from 0 to 1, is bare
    double m_season;            // how far the leaves take the colour of the photograph
    Color m_stem;
    Color m_leaves;
    Color m_bare;               // bare twigs
};
