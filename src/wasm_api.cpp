// Slufter3D - C interface exported to JavaScript
// Author: Jan de Kort
// Created: 2026-11-16
#include "Game.h"

#include "Check.h"
#include "Spray.h"

#include <memory>
#include <string>
#include <vector>

#define SLUFTER_EXPORT(name) __attribute__((export_name(#name)))

namespace
{
    // Struct App: everything the page talks to
    struct App
    {
        std::vector<unsigned char> m_file;  // the world file, as the page handed it over
        std::unique_ptr<Game> m_game;
        Mat4 m_viewProjection;
        float m_eye[3] = { 0.0f, 0.0f, 0.0f };
        float m_gaze[3] = { 0.0f, 0.0f, 0.0f };
        float m_clip[2] = { 0.0f, 0.0f };
        float m_tiles[6] = { 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f };
        std::vector<float> m_nodes;         // the heights of the nodes of the finest grid
        std::vector<float> m_nodeColors;    // and their colours: r, g, b for each
        std::string m_hud;
    };

    App& app()
    {
        static App instance;
        return instance;
    }

    Game& game()
    {
        require(app().m_game != nullptr, "slufter_init has not been called");
        return *app().m_game;
    }
}

extern "C"
{

// Room for the world file (docs/data/world.bin); the page copies the file to the address returned
SLUFTER_EXPORT(slufter_alloc) unsigned char* slufter_alloc(int size)
{
    app().m_file.assign((size_t) (size > 0 ? size : 0), 0);
    return app().m_file.data();
}

// Reads the world file and builds the world and its mesh; the mesh does not change afterwards
SLUFTER_EXPORT(slufter_init) void slufter_init()
{
    App& a = app();
    a.m_game = std::make_unique<Game>(WorldData::parse(a.m_file.data(), a.m_file.size()));
    a.m_file.clear();
    a.m_file.shrink_to_fit();
}

SLUFTER_EXPORT(slufter_reset) void slufter_reset()
{
    game().reset();
}

// forward: +1->ahead, strafe: +1->right, turn: +1->clockwise, climb: +1->up
SLUFTER_EXPORT(slufter_set_controls) void slufter_set_controls(float forward, float strafe, float turn, float climb)
{
    Controls controls;
    controls.m_forward = forward;
    controls.m_strafe = strafe;
    controls.m_turn = turn;
    controls.m_climb = climb;
    game().setControls(controls);
}

// 0->5 km/h, 1->20 km/h, 2->50 km/h; other values are taken as the nearest of these
SLUFTER_EXPORT(slufter_set_pace) void slufter_set_pace(int pace)
{
    game().setPace(pace <= 0 ? Walker::Pace::Walk : (pace == 1 ? Walker::Pace::Cycle : Walker::Pace::Drive));
}

// Turns the head [rad]: turn clockwise, lift upwards
SLUFTER_EXPORT(slufter_look) void slufter_look(float turn, float lift)
{
    game().look(turn, lift);
}

// Higher (+) or lower (-) by a number of notches; the last notch down lands
SLUFTER_EXPORT(slufter_rise) void slufter_rise(float notches)
{
    game().rise(notches);
}

SLUFTER_EXPORT(slufter_land) void slufter_land()
{
    game().land();
}

// Puts the visitor in front of a house; returns 0 when the number does not exist
SLUFTER_EXPORT(slufter_goto) int slufter_goto(int houseNumber)
{
    return game().goTo(houseNumber) ? 1 : 0;
}

// Puts the visitor down at a spot given in metres east and north of the origin
SLUFTER_EXPORT(slufter_place) void slufter_place(float east, float north, float headingDegrees)
{
    game().place(east, north, headingDegrees);
}

// The park as it was in an era: 0->1957 to 1971, 1->1971 to 1993, 2->1993 to 2013, 3->2013 to today. The mesh
// changes: the page reads the vertices and their counts again
SLUFTER_EXPORT(slufter_set_era) void slufter_set_era(int era)
{
    game().setEra(era);
}

// The trees as the aerial photograph shows them, in the time of year it was taken (1), or in their own green
// (0, as the world starts). The mesh changes: the page reads the vertices and their counts again
SLUFTER_EXPORT(slufter_set_season) void slufter_set_season(int season)
{
    game().setSeason(season != 0);
}

SLUFTER_EXPORT(slufter_era) int slufter_era()
{
    return game().getWorld().getEra();
}

SLUFTER_EXPORT(slufter_step) void slufter_step(float elapsed)
{
    game().step(elapsed);
}

// The mesh holds, in this order: the land, the sea, everything that stands on the land, the trees, the ponds
// and ditches, and the roads. The counts below say where each begins and ends.
SLUFTER_EXPORT(slufter_vertex_count) int slufter_vertex_count()
{
    return (int) game().getScene().getMesh().vertexCount();
}

// The first vertices are the land, on which the page draws its tiles
SLUFTER_EXPORT(slufter_ground_vertex_count) int slufter_ground_vertex_count()
{
    return (int) game().getScene().groundVertexCount();
}

// The sea comes just after the land
SLUFTER_EXPORT(slufter_sea_vertex_count) int slufter_sea_vertex_count()
{
    return (int) game().getScene().seaVertexCount();
}

// The trees come just before the flat vertices, so that the page can leave them out
SLUFTER_EXPORT(slufter_tree_vertex_count) int slufter_tree_vertex_count()
{
    return (int) game().getScene().treeVertexCount();
}

// The last vertices lie flat on the ground (water, then roads), to be drawn nudged towards the eye
SLUFTER_EXPORT(slufter_flat_vertex_count) int slufter_flat_vertex_count()
{
    return (int) game().getScene().flatVertexCount();
}

// The first of the flat vertices are the ponds and ditches
SLUFTER_EXPORT(slufter_water_vertex_count) int slufter_water_vertex_count()
{
    return (int) game().getScene().waterVertexCount();
}

// A vertex is 28 bytes: six floats, x, y, z and the colour of the surface r, g, b, then the way it faces as two
// unsigned numbers of 16 bits, see Mesh::packNormal. No light is in the colours: the page lights the world
SLUFTER_EXPORT(slufter_bytes_per_vertex) int slufter_bytes_per_vertex()
{
    return (int) Mesh::bytesPerVertex();
}

SLUFTER_EXPORT(slufter_vertices) const Vertex* slufter_vertices()
{
    return game().getScene().getMesh().data();
}

// What the triangles of the mesh are made of: runs of two unsigned numbers of 32 bits, the first vertex of the
// run and its Material (core/Material.h); a run lasts until the next one begins
SLUFTER_EXPORT(slufter_material_run_count) int slufter_material_run_count()
{
    return (int) game().getScene().getMesh().getRuns().size();
}

SLUFTER_EXPORT(slufter_material_runs) const MaterialRun* slufter_material_runs()
{
    return game().getScene().getMesh().getRuns().data();
}

// The crowns of the trees are not in the mesh: they are sprays, ends of branches, that the page draws as cards
// with a picture of twigs and needles. A spray is sixteen floats, see models/Spray.h
SLUFTER_EXPORT(slufter_spray_count) int slufter_spray_count()
{
    return (int) game().getScene().getSprays().size();
}

SLUFTER_EXPORT(slufter_bytes_per_spray) int slufter_bytes_per_spray()
{
    return (int) sizeof(Spray);
}

SLUFTER_EXPORT(slufter_sprays) const Spray* slufter_sprays()
{
    return game().getScene().getSprays().data();
}

// The lens: the angle the picture spans from top to bottom [deg]. 68 is the wide view the visit starts with;
// a 50 mm lens on 35 mm film sees 27, a 100 mm lens 14
SLUFTER_EXPORT(slufter_set_field_of_view) void slufter_set_field_of_view(float degrees)
{
    game().setFieldOfView(degrees);
}

SLUFTER_EXPORT(slufter_field_of_view) float slufter_field_of_view()
{
    return (float) game().getScene().getFieldOfView();
}

// Sixteen floats, column-major
SLUFTER_EXPORT(slufter_view_projection) const float* slufter_view_projection(float aspect)
{
    App& a = app();
    a.m_viewProjection = game().getScene().viewProjection(game().getWalker(), aspect);
    return a.m_viewProjection.m;
}

// Three floats
SLUFTER_EXPORT(slufter_eye) const float* slufter_eye()
{
    App& a = app();
    const Vec3 eye = game().getWalker().eye();
    a.m_eye[0] = (float) eye.x;
    a.m_eye[1] = (float) eye.y;
    a.m_eye[2] = (float) eye.z;
    return a.m_eye;
}

// Three floats: the unit vector the eyes look along
SLUFTER_EXPORT(slufter_gaze) const float* slufter_gaze()
{
    App& a = app();
    const Vec3 gaze = game().getWalker().gaze();
    a.m_gaze[0] = (float) gaze.x;
    a.m_gaze[1] = (float) gaze.y;
    a.m_gaze[2] = (float) gaze.z;
    return a.m_gaze;
}

// Two floats: the nearest and the furthest distance drawn [m]; the nearest grows with the altitude
SLUFTER_EXPORT(slufter_clip) const float* slufter_clip()
{
    App& a = app();
    a.m_clip[0] = (float) game().getScene().nearPlane(game().getWalker());
    a.m_clip[1] = (float) game().getScene().getFar();
    return a.m_clip;
}

// Six floats: the finest grid of the ground, its west, south, east and north in metres east and north of the
// origin and the size of its tiles [m], and how much lighter and darker the page draws these tiles in turn
SLUFTER_EXPORT(slufter_tiles) const float* slufter_tiles()
{
    App& a = app();
    const TerrainLevel& finest = game().getWorld().getTerrain().getLevel(0);
    a.m_tiles[0] = (float) finest.getWest();
    a.m_tiles[1] = (float) finest.getSouth();
    a.m_tiles[2] = (float) finest.getEast();
    a.m_tiles[3] = (float) finest.getNorth();
    a.m_tiles[4] = (float) finest.getCell();
    a.m_tiles[5] = (float) game().getScene().getTileContrast();
    return a.m_tiles;
}

// The heights of the nodes of the finest grid [m NAP], rows from south to north, each from west to east: the
// page stands the grass on the ground with them. The grid is that of slufter_tiles; a row has
// slufter_node_columns nodes
SLUFTER_EXPORT(slufter_node_heights) const float* slufter_node_heights()
{
    App& a = app();
    const TerrainLevel& finest = game().getWorld().getTerrain().getLevel(0);
    a.m_nodes.clear();
    a.m_nodes.reserve(finest.getNx() * finest.getNz());
    for (size_t j = 0; j < finest.getNz(); ++j)
    {
        for (size_t i = 0; i < finest.getNx(); ++i)
        {
            a.m_nodes.push_back((float) finest.nodeHeight(i, j));
        }
    }
    return a.m_nodes.data();
}

// The colour of the ground at those nodes, as the mesh has it: r, g, b for each, without light
SLUFTER_EXPORT(slufter_node_colors) const float* slufter_node_colors()
{
    App& a = app();
    const std::vector<Color> colors = game().getScene().groundColors(game().getWorld().getTerrain().getLevel(0));
    a.m_nodeColors.clear();
    a.m_nodeColors.reserve(3 * colors.size());
    for (const Color& color : colors)
    {
        a.m_nodeColors.push_back(color.r);
        a.m_nodeColors.push_back(color.g);
        a.m_nodeColors.push_back(color.b);
    }
    return a.m_nodeColors.data();
}

SLUFTER_EXPORT(slufter_node_columns) int slufter_node_columns()
{
    return (int) game().getWorld().getTerrain().getLevel(0).getNx();
}

SLUFTER_EXPORT(slufter_node_rows) int slufter_node_rows()
{
    return (int) game().getWorld().getTerrain().getLevel(0).getNz();
}

// Distance over which the land fades into the haze on a clear day [m]
SLUFTER_EXPORT(slufter_fog_range) float slufter_fog_range()
{
    return (float) game().getScene().getFogRange();
}

// Zero terminated, fields separated by |; see Game::hudString
SLUFTER_EXPORT(slufter_hud) const char* slufter_hud()
{
    app().m_hud = game().hudString();
    return app().m_hud.c_str();
}

}
