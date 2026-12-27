// Slufter3D - the picture: the mesh of the world and the visitor's camera
// Author: Jan de Kort
// Created: 2026-11-16
#pragma once

#include "Math.h"
#include "Mesh.h"
#include "Spray.h"

#include <cstddef>
#include <vector>

class Terrain;
class TerrainLevel;
class Walker;
class World;

// Class Scene
// The world does not change within an era, so its mesh is built once for each. The buffer holds, in this order,
// the land, the sea, everything that stands on the land, the trees, the ponds and ditches, and the roads, so
// that the page can give each its own surface and leave the trees out. The mesh holds no light and no sky:
// those are the page's. Water and roads lie flat on the land; the page nudges them towards the eye, so that
// they never flicker against the ground they lie on.
class Scene
{
public:
    Scene();

    // Mutator
    void build(const World& world);

    // Mutator
    // true->the trees are drawn as the aerial photograph shows them, in the time of year it was taken;
    // false->in their own green. Shows at the next build
    void setSeason(bool season) { m_season = season; }
    void setFieldOfView(double degrees);    // the lens: 68 is the wide view of a visitor, 27 that of a 50 mm lens

    // Accessor
    const Mesh& getMesh() const { return m_mesh; }
    // The crowns of the trees: the ends of their branches, which the page draws as cards with a picture
    const std::vector<Spray>& getSprays() const { return m_sprays; }
    size_t groundVertexCount() const { return m_groundVertexCount; } // the first ones: the land, without the sea
    size_t seaVertexCount() const { return m_seaVertexCount; }     // just after the land
    size_t treeVertexCount() const { return m_treeVertexCount; }   // just before the flat ones
    size_t flatVertexCount() const { return m_flatVertexCount; }   // the last ones of the buffer: water, then roads
    size_t waterVertexCount() const { return m_waterVertexCount; } // the first of the flat ones
    bool getSeason() const { return m_season; }
    // The colour of the ground at every node of a grid, as the mesh has it, rows from south to north: the page
    // gives the grass the colour of the ground it stands on
    std::vector<Color> groundColors(const TerrainLevel& level) const;
    Mat4 viewProjection(const Walker& walker, double aspect) const;
    double nearPlane(const Walker& walker) const;   // nearest distance drawn [m]
    double getFar() const { return m_far; }         // furthest distance drawn [m]
    double getFieldOfView() const;      // from top to bottom of the picture [deg]
    // beach: share of sand that the sea brings, in [0, 1]; dry and light: the patch the ground lies in, in [-1, 1]
    Color groundColor(double height, double slope, double sunny, double beach, double dry, double light) const;
    double getFogRange() const { return m_fogRange; }
    double getTileContrast() const { return m_tileContrast; }

private:
    void addGround(const Terrain& terrain);
    // The land of one grid; the sea over its low tiles goes into sea, four corners a strip
    void addLevel(const TerrainLevel& level, const TerrainLevel* finer, std::vector<Vec3>& sea);
    void addSeaAround(const TerrainLevel& coarsest);
    void addWater(const Terrain& terrain);
    void addRoads(const World& world);
    void addTrees(const World& world);
    // Steps from the sea to every tile of a grid over low ground: 0 on the sea, more on beach and salt marsh;
    // -1 where the sea does not reach
    std::vector<int> stepsFromSea(const TerrainLevel& level) const;
    // Struct GroundNode: the ground at a node of a grid
    struct GroundNode
    {
        Color m_color;
        Vec3 m_normal;      // the way the ground faces
    };

    // The ground at every node of a grid, rows from south to north
    std::vector<GroundNode> groundNodes(const TerrainLevel& level, const std::vector<int>& steps) const;
    // Gentle, irregular patches in [-1, 1], the same on every run; every seed gives other patches
    double patches(double east, double north, double cell, unsigned seed) const;

    // Struct Patch: one layer of the patches on the ground
    struct Patch
    {
        double m_size;      // distance between the bumps of its noise [m]
        double m_weight;
        double m_turn;      // its lattice is turned this far, so that no layer runs along the grid [rad]
    };

    Mesh m_mesh;
    std::vector<Spray> m_sprays;
    bool m_season;          // true->the trees take their colours from the aerial photograph
    size_t m_groundVertexCount;
    size_t m_seaVertexCount;
    size_t m_treeVertexCount;
    size_t m_flatVertexCount;
    size_t m_waterVertexCount;
    double m_fieldOfView;
    double m_near;          // nearest distance drawn, on the ground [m]
    double m_nearPerHeight; // and what it grows by per metre of altitude
    double m_nearMax;
    double m_far;
    double m_fogRange;      // distance over which the land fades into the horizon [m]
    Color m_grass;          // low, sheltered ground
    Color m_marram;         // dune tops
    Color m_meadow;         // the polder
    Color m_sand;           // steep, bare slopes and the beach
    Color m_dry;            // straw: patches of drier vegetation
    Color m_lush;           // patches of deeper green
    Color m_water;
    Color m_sea;
    Color m_asphalt;
    Color m_bricks;
    Color m_shell;          // shell paths
    Color m_track;          // unpaved roads
    double m_meadowHeight;  // ground below this is polder [m NAP]
    double m_duneHeight;    // ground above this is all marram [m NAP]
    double m_sandSlope;     // slope from which sand shows
    double m_beachHeight;   // ground below this that the sea can reach is beach [m NAP]
    double m_beachReach;    // and no further from the sea than this [m]
    std::vector<Patch> m_patches; // broad to fine
    double m_shrubBelow;    // vegetation lower than this is drawn as a shrub, higher as a pine [m]
    double m_sunnySlope;    // a slope this steep or steeper counts wholly as facing the sun or away from it
    double m_sunnyDry;      // such a slope is this much drier where it faces the sun, lusher where it faces away
    double m_sunnyBare;     // and counts as this much steeper, or less steep, for showing sand
    double m_sunEast;       // the ground rises this way where it faces the sun at noon: east
    double m_sunNorth;      // and north
    double m_patchTint;     // how far a patch shifts the vegetation towards m_dry or m_lush
    double m_patchLight;    // how much lighter or darker a patch makes the ground
    double m_tileContrast;  // the page draws the tiles of the finest grid this much lighter and darker in turn
    double m_roadLift;      // roads lie this far above the ground [m]
    double m_waterLift;     // water above its measured level [m]
    double m_seaReach;      // the sea is drawn this far beyond the last grid [m]
};
