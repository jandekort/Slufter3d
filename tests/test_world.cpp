// Slufter3D - native tests of the world, the visitor and the picture, on the packed world file
// Author: Jan de Kort
// Created: 2026-11-16
#include "Game.h"
#include "Model.h"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>

namespace
{
    int failures = 0;

    void check(bool condition, const std::string& what)
    {
        std::cout << (condition ? "  ok    " : "  FAIL  ") << what << std::endl;
        failures += condition ? 0 : 1;
    }

    // Lets time pass with the controls as they are; returns the distance covered over the ground
    double run(Game& game, double seconds)
    {
        const double dt = 1.0 / 60.0;
        const double east = game.getWalker().getEast();
        const double north = game.getWalker().getNorth();
        for (int k = 0; k < (int) std::lround(seconds / dt); ++k)
        {
            game.step(dt);
        }
        return std::hypot(game.getWalker().getEast() - east, game.getWalker().getNorth() - north);
    }

    Controls ahead()
    {
        Controls controls;
        controls.m_forward = 1.0;
        return controls;
    }

    // Colour of the first triangle that lies over a point, blended from its corners as the page does: the
    // ground there, before the light falls on it
    Color groundColourAt(const Scene& scene, double east, double north)
    {
        const Mesh& mesh = scene.getMesh();
        for (size_t t = 0; t < mesh.vertexCount() / 3; ++t)
        {
            const Vertex* p = mesh.data() + 3 * t;
            const double ax = p[0].x, an = -p[0].z, bx = p[1].x, bn = -p[1].z, cx = p[2].x, cn = -p[2].z;
            const double d = (bn - cn) * (ax - cx) + (cx - bx) * (an - cn);
            if (std::fabs(d) < 1.0e-12)
            {
                continue;
            }
            const double wa = ((bn - cn) * (east - cx) + (cx - bx) * (north - cn)) / d;
            const double wb = ((cn - an) * (east - cx) + (ax - cx) * (north - cn)) / d;
            if (wa >= 0.0 && wb >= 0.0 && wa + wb <= 1.0)
            {
                const double wc = 1.0 - wa - wb;
                return Color((float) (wa * p[0].r + wb * p[1].r + wc * p[2].r), (float) (wa * p[0].g + wb * p[1].g + wc * p[2].g),
                    (float) (wa * p[0].b + wb * p[1].b + wc * p[2].b));
            }
        }
        return Color(0.0f, 0.0f, 0.0f);
    }
}

int main(int argc, char** argv)
{
    const std::string path = argc > 1 ? argv[1] : "docs/data/world.bin";
    std::ifstream in(path, std::ios::binary);
    const std::vector<unsigned char> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    check(!bytes.empty(), "the world file opens: " + path);
    if (bytes.empty())
    {
        return 1;
    }
    const WorldData data = WorldData::parse(bytes.data(), bytes.size());
    Game game(data);
    const World& world = game.getWorld();
    const Terrain& terrain = world.getTerrain();
    const double pi = 3.14159265358979323846;

    { // The ground
        check(terrain.levelCount() == 3, "three grids of ground");
        const TerrainLevel& park = terrain.getLevel(0);
        check(park.getCell() == 3.0, "the park in tiles of 3 m");
        double low = 1.0e9;
        double high = -1.0e9;
        for (size_t j = 0; j < park.getNz(); ++j)
        {
            for (size_t i = 0; i < park.getNx(); ++i)
            {
                low = std::min(low, park.nodeHeight(i, j));
                high = std::max(high, park.nodeHeight(i, j));
            }
        }
        check(low > -2.0 && high > 10.0 && high < 25.0, "measured heights, nothing scaled: " + std::to_string(low) + " to "
            + std::to_string(high) + " m NAP");
        // Along the edge of every grid the next, coarser one is equally high: no cracks
        for (size_t k = 0; k + 1 < terrain.levelCount(); ++k)
        {
            const TerrainLevel& fine = terrain.getLevel(k);
            const TerrainLevel& coarse = terrain.getLevel(k + 1);
            double worst = 0.0;
            for (int s = 0; s <= 400; ++s)
            {
                const double t = (double) s / 400.0;
                const double east = mix(fine.getWest(), fine.getEast(), t);
                const double north = mix(fine.getSouth(), fine.getNorth(), t);
                for (const double e : { fine.getWest(), fine.getEast() })
                {
                    worst = std::max(worst, std::fabs(fine.height(e, north) - coarse.height(e, north)));
                }
                for (const double n : { fine.getSouth(), fine.getNorth() })
                {
                    worst = std::max(worst, std::fabs(fine.height(east, n) - coarse.height(east, n)));
                }
            }
            check(worst < 1.0e-6, "grid " + std::to_string(k) + " meets the next without a crack: " + std::to_string(worst) + " m");
            check(coarse.contains(fine.getWest(), fine.getSouth()) && coarse.contains(fine.getEast(), fine.getNorth()),
                "grid " + std::to_string(k) + " lies within the next");
        }
        const TerrainLevel& horizon = terrain.getLevel(2);
        check(terrain.seaAt(horizon.getWest() + 500.0, 0.0) && !terrain.seaAt(0.0, 0.0), "sea in the west, land in the park");
        check(terrain.height(-1.0e6, 0.0) < 0.0, "beyond the grids there is only sea");
        check(!terrain.seaAt(397.5, 130.5) && terrain.height(397.5, 130.5) < -0.1,
            "the shore of the pond in the polder lies below 0 m NAP, and is no sea");
        check(!terrain.seaAt(499.5, 49.5), "the polder in the south-east is no sea");
    }

    { // Houses
        const std::vector<House>& houses = world.getHouses();
        check(houses.size() == 394, "394 houses and pitches");
        check(std::count_if(houses.begin(), houses.end(), [](const House& h) { return h.m_pitch; }) == 60, "60 of them pitches");
        double worst = 0.0;
        for (const House& house : houses)
        {
            worst = std::max(worst, std::fabs(house.m_site.m_floor.y - terrain.height(house.m_east, house.m_north)));
        }
        check(worst < 2.0, "every floor near the ground it stands on: at most " + std::to_string(worst) + " m");
        const House* h449 = world.findHouse(449);
        check(h449 != nullptr && h449->m_type == "8L" && std::string(h449->m_model->name()) == "Luxe8L", "449 is an 8L, drawn as Luxe8L");
        const House* h452 = world.findHouse(452);
        check(h452 != nullptr && h452->m_type == "6EL" && std::string(h452->m_model->name()) == "Luxe6EL", "452 is a 6EL, drawn as Luxe6EL");
        const House* h427 = world.findHouse(427);
        check(h427 != nullptr && h427->m_type == "8EL" && std::string(h427->m_model->name()) == "Luxe6EL", "427 is an 8EL, drawn as Luxe6EL");
        const House* h405 = world.findHouse(405);
        const House* h412 = world.findHouse(412);
        check(h405 != nullptr && h412 != nullptr && h405->m_type == "10LT" && h412->m_type == "10L"
            && std::string(h405->m_model->name()) == "Luxe10L" && h405->m_model == h412->m_model,
            "405, a 10LT, and 412, a 10L, are drawn by the same model, Luxe10L");
        const House* h411 = world.findHouse(411);
        check(h411 != nullptr && h411->m_type == "12L" && std::string(h411->m_model->name()) == "Luxe12L"
            && std::fabs(h411->m_site.m_width - 12.05) < 0.01, "411 is a 12L, drawn as Luxe12L on the plan of the BGT");
        const House* h404 = world.findHouse(404);
        check(h404 != nullptr && std::fabs(std::remainder(std::atan2(h404->m_site.m_axisWidth.x, -h404->m_site.m_axisWidth.z)
            * 180.0 / pi - 279.2, 360.0)) < 0.1, "404 is turned, with its wing at the end where the BGT has it");
        const House* h26 = world.findHouse(26);
        check(h26 != nullptr && h26->m_type == "6CK" && std::string(h26->m_model->name()) == "Comfort8C", "26 is a 6CK, drawn as Comfort8C");
        const House* h14 = world.findHouse(14);
        const House* h15 = world.findHouse(15);
        check(h14 != nullptr && h15 != nullptr && h14->m_semi && h15->m_semi
            && std::fabs(std::hypot(h14->m_east - h15->m_east, h14->m_north - h15->m_north) - h14->m_site.m_length) < 1.2,
            "14 and 15 are the two halves of one block, side by side");
        if (h14 != nullptr && h15 != nullptr)
        {
            const House& back = h14->m_site.m_mirrored ? *h14 : *h15;
            const House& front = h14->m_site.m_mirrored ? *h15 : *h14;
            const Vec3 offset(front.m_east - back.m_east, 0.0, -(front.m_north - back.m_north));
            check(std::string(h14->m_model->name()) == "Comfort4C" && h14->m_model == h15->m_model
                && h14->m_site.m_mirrored != h15->m_site.m_mirrored, "both halves are drawn by Comfort4C, one as its mirror image");
            check(std::fabs(dot(offset, front.m_site.m_axisWidth) - 1.22) < 0.05,
                "the mirrored half stands 1.22 m back from the other, as in the BGT: " + std::to_string(dot(offset, front.m_site.m_axisWidth)));
            Mesh frontMesh;
            Mesh backMesh;
            front.m_model->build(frontMesh, front.m_site);
            back.m_model->build(backMesh, back.m_site);
            check(backMesh.vertexCount() == frontMesh.vertexCount() + 3 * 14,
                "the half that stands back has the brick fence between the terraces, 14 triangles more: "
                + std::to_string(((long) backMesh.vertexCount() - (long) frontMesh.vertexCount()) / 3));
        }
        check(std::any_of(houses.begin(), houses.end(), [](const House& h)
            {
                return h.m_name == "Visdiefje" && std::fabs(h.m_site.m_length - 6.0) < 0.01 && std::fabs(h.m_site.m_width - 5.2) < 0.01;
            }), "the Visdiefje is there, with walls of 6.0 m by 5.2 m");
        check(std::count_if(houses.begin(), houses.end(), [](const House& h)
            {
                return h.m_type == "Visdiefje" && std::string(h.m_model->name()) == "BungalowRood";
            }) == 2, "two bungalows of the Visdiefje type, both drawn as the red bungalow of the old park");
        check(std::any_of(houses.begin(), houses.end(), [](const House& h)
            {
                return h.m_type == "Visdiefje" && std::hypot(h.m_east - 73.8, h.m_north - 10.5) < 3.0;   // RD 118774, 574711
            }), "the second Visdiefje stands at RD 118774, 574711");
        check(std::none_of(houses.begin(), houses.end(), [](const House& h)
            {
                return std::hypot(h.m_east - 40.0, h.m_north - 41.3) < 3.0;   // RD 118740, 574741
            }), "the bicycle rental is left out");
        check(std::none_of(houses.begin(), houses.end(), [](const House& h)
            {
                return std::hypot(h.m_east - 41.9, h.m_north - 17.7) < 3.0;   // RD 118742, 574718
            }), "the building once taken for a second Visdiefje is left out");
        check(world.findHouse(9999) == nullptr, "no house 9999");
        { // The eras of the park: each shows its own houses, and today's come back unchanged
            World eras(data);
            const auto count = [&](const char* start)
            {
                return std::count_if(eras.getHouses().begin(), eras.getHouses().end(), [&](const House& h)
                    {
                        return std::string(h.m_model->name()).rfind(start, 0) == 0;
                    });
            };
            check(eras.getEra() == WorldData::today() && eras.getHouses().size() == 394, "the world starts today, with 394 houses and pitches");
            eras.setEra(0);
            check(count("Bungalow") == 51 && count("Comfort") == 0 && count("Luxe") == 0 && count("Chalet") == 0 && count("SafariTent") == 0,
                "1957 to 1971: the 51 white bungalows, no chalets, none of today's bungalows: " + std::to_string(count("Bungalow")));
            check(std::any_of(eras.getHouses().begin(), eras.getHouses().end(), [](const House& h)
                {
                    return h.m_name == "Grutto" && std::string(h.m_model->name()) == "BungalowGeel";
                }), "Grutto is there, yellow");
            check(eras.findHouse(449) == nullptr, "house 449 is not there yet");
            check(eras.findHouse(12) != nullptr && eras.findHouse(12)->m_name == "Grutto" && eras.findHouse(12)->m_type == "B4",
                "number 12 is Grutto, of type B4");
            check(eras.findHouse(44) != nullptr && std::string(eras.findHouse(44)->m_model->name()) == "BungalowRood"
                && eras.findHouse(44)->m_type == "A4", "number 44, which still stands, is found by its old number and type");
            check(eras.findHouse(502) != nullptr, "Krimweg 73 stood there already");
            check(count("Taveerne") == 1 && !eras.hasReception(), "the Taveerne stands where the central building will come");
            eras.setEra(1);
            check(count("Bungalow") == 51 && count("Chalet") == 30 && count("SafariTent") == 0, "1971 to 1993: with the 30 chalets: "
                + std::to_string(count("Chalet")));
            eras.setEra(2);
            check(count("Comfort") > 200 && count("Luxe") == 0 && count("Notched") == 0 && count("Bungalow") == 2,
                "1993 to 2013: the Comfort bungalows without the Luxe ones; of the old ones the two that still stand");
            eras.setEra(7);
            check(count("Taveerne") == 0 && eras.hasReception(), "from 1993 the central building, and no Taveerne");
            check(eras.getEra() == 2, "an era that does not exist is ignored");
            eras.setEra(WorldData::today());
            check(eras.getHouses().size() == 394 && count("Luxe") > 40, "today: 394 again, with the Luxe bungalows");
            check(eras.findHouse(12) != nullptr && eras.findHouse(12)->m_name.empty() && eras.findHouse(81) != nullptr
                && std::string(eras.findHouse(81)->m_model->name()) != "Chalet", "today the numbers are those of today's houses");
        }
        // The front of a house is free of its own walls
        const House* h17 = world.findHouse(17);
        check(h17 != nullptr && world.insideHouse(*h17, h17->m_east, h17->m_north, 0.0)
            && !world.insideHouse(*h17, h17->m_east + 8.0 * h17->m_site.m_axisWidth.x, h17->m_north - 8.0 * h17->m_site.m_axisWidth.z, 0.0),
            "a house holds its centre and not the spot 8 m in front of it");
    }

    { // Roads and water
        check(data.m_roadKinds.size() > 10000, "roads of the BGT: " + std::to_string(data.m_roadKinds.size()) + " triangles");
        bool found[4] = { false, false, false, false };
        bool right = true;
        for (size_t k = 0; k < data.m_roadKinds.size(); k += 97)
        {
            if ((data.m_roadEras[k] & (1u << WorldData::today())) == 0)
            {
                continue;       // a road of the old park
            }
            const float* t = data.m_roadCorners.data() + 6*k;
            const World::Surface surface = world.surfaceAt((t[0] + t[2] + t[4]) / 3.0, (t[1] + t[3] + t[5]) / 3.0);
            const World::Surface expected[] = { World::Surface::Asphalt, World::Surface::Bricks, World::Surface::Shells,
                World::Surface::Sand };
            found[data.m_roadKinds[k]] = true;
            right = right && (surface == expected[data.m_roadKinds[k]] || surface == World::Surface::Water);
        }
        check(right, "the surface underfoot is that of the road triangle there");
        check(found[0] && found[1] && found[2] && found[3], "asphalt, bricks, shells and sand all occur");
        { // The roads of the old park: unpaved, and only there before 1993
            World then(data);
            const unsigned int old = 1u << 0;
            const unsigned int now = 1u << WorldData::today();
            size_t oldRoads = 0;
            bool sand = true;
            bool gone = true;
            bool both = true;
            for (size_t k = 0; k < data.m_roadKinds.size(); ++k)
            {
                const unsigned int eras = data.m_roadEras[k];
                both = both && ((eras & old) != 0) == ((eras & (1u << 1)) != 0);
                if ((eras & old) != 0 && (eras & now) == 0)
                {
                    ++oldRoads;
                    sand = sand && data.m_roadKinds[k] == 3;
                }
            }
            check(oldRoads > 5000, "roads of the old park: " + std::to_string(oldRoads) + " triangles");
            check(sand, "every road of the old park is unpaved");
            check(both, "1957 to 1971 and 1971 to 1993 have the same roads");
            then.setEra(0);
            for (size_t k = 0; k < data.m_roadKinds.size(); k += 53)
            {
                const float* t = data.m_roadCorners.data() + 6*k;
                const World::Surface surface = then.surfaceAt((t[0] + t[2] + t[4]) / 3.0, (t[1] + t[3] + t[5]) / 3.0);
                if ((data.m_roadEras[k] & old) == 0)
                {
                    // A road of today in the park: before 1993 there is dune there, or an old road, never paving
                    gone = gone && (surface == World::Surface::Dunes || surface == World::Surface::Sand
                        || surface == World::Surface::Water);
                }
                else if (data.m_roadKinds[k] == 3 && (data.m_roadEras[k] & now) == 0)
                {
                    sand = sand && (surface == World::Surface::Sand || surface == World::Surface::Water);
                }
            }
            check(sand, "before 1993 the old roads are underfoot, as sand");
            check(gone, "before 1993 the paving of today's park roads is not there");
        }
        // The pond in the middle of the park, RD 118927, 575100
        const double pondEast = 118927.0 - data.m_originEast;
        const double pondNorth = 575100.0 - data.m_originNorth;
        check(terrain.waterAt(pondEast, pondNorth) && !world.standable(pondEast, pondNorth) && world.blocked(pondEast, pondNorth),
            "the pond in the park is water, and nobody stands in it");
        check(world.surfaceAt(pondEast, pondNorth) == World::Surface::Water, "its surface is water");
    }

    // On the ground beside the lookout tower, where the visit started before it started above the tower
    const double besideEast = data.m_towerEast + 10.8;
    const double besideNorth = data.m_towerNorth + 2.5;

    { // The start: just above the lookout tower, never inside it
        game.reset();
        const Walker& walker = game.getWalker();
        const double top = world.getTower().getHeight();
        const double above = world.clearanceAt(data.m_towerEast, data.m_towerNorth);
        check(std::hypot(walker.getEast() - data.m_towerEast, walker.getNorth() - data.m_towerNorth) < 0.01
            && std::fabs(walker.getHeading() - 0.125 * pi) < 1.0e-9 && walker.getPitch() < 0.0,
            "the visit starts over the lookout tower, looking north-north-east and a little down");
        check(walker.isFlying() && walker.getAltitude() == above && above > top && above < top + 1.0,
            "just above its railings: " + std::to_string(above) + " m, the railings " + std::to_string(top) + " m");
        check(walker.getPace() == Walker::Pace::Cycle, "at 20 km/h");
        run(game, 3.0);
        check(walker.getAltitude() == above, "landed, he stands there");
        game.land();
        run(game, 8.0);
        check(walker.getAltitude() == above, "landing again changes nothing");
        game.setControls(ahead());
        run(game, 4.0);
        check(walker.getEast() - data.m_towerEast > 5.0 && !world.inTower(walker.getEast(), walker.getNorth())
            && walker.getAltitude() < above, "the tower does not hold the visitor: he walks off it to the east, coming down");
        game.setControls(Controls());
        run(game, 10.0);
        check(!walker.isFlying(), "and stands beside it, without being told to land");
        game.reset();
        game.rise(5.0);
        run(game, 4.0);
        game.land();
        run(game, 10.0);
        check(walker.getAltitude() > top && std::fabs(walker.getAltitude() - above) < 0.2,
            "coming down from higher up, he stops above the tower too");
        // Lower than its railings the tower stops him like any wall
        game.place(besideEast, besideNorth, 257.5);
        game.rise(1.0);
        run(game, 3.0);
        game.setControls(ahead());
        bool entered = false;
        double nearest = 1.0e9;
        for (int k = 0; k < 600; ++k)
        {
            game.step(1.0 / 60.0);
            entered = entered || world.inTower(walker.getEast(), walker.getNorth());
            nearest = std::min(nearest, std::hypot(walker.getEast() - data.m_towerEast, walker.getNorth() - data.m_towerNorth));
        }
        check(walker.isFlying() && !entered && nearest < 2.5,
            "flying lower than the railings, the visitor slides along the walls of the tower, never into it");
        game.setControls(Controls());
    }

    { // Walking
        game.place(besideEast, besideNorth, 257.5);
        const Walker& walker = game.getWalker();
        check(!world.blocked(walker.getEast(), walker.getNorth()) && !walker.isFlying(), "beside the tower is free ground");
        game.setPace(Walker::Pace::Walk);
        const House* h17 = world.findHouse(17);
        check(game.goTo(17), "goes to house 17");
        const double toHouse = std::atan2(h17->m_east - walker.getEast(), h17->m_north - walker.getNorth());
        check(std::fabs(std::remainder(toHouse - walker.getHeading(), 2.0 * pi)) < 0.3, "and faces it");
        game.setControls(ahead());
        run(game, 60.0);
        check(!world.insideHouse(*h17, walker.getEast(), walker.getNorth(), 0.0)
            && std::hypot(h17->m_east - walker.getEast(), h17->m_north - walker.getNorth()) < 12.0,
            "walking on, its wall stops the visitor");
        check(std::fabs(walker.eye().y - terrain.height(walker.getEast(), walker.getNorth()) - walker.getEyeHeight()) < 0.05,
            "the eyes are 1.7 m above the ground");
        game.setControls(Controls());
    }

    { // Flying
        game.place(besideEast, besideNorth, 257.5);
        const Walker& walker = game.getWalker();
        game.rise(1.0);
        run(game, 4.0);
        check(walker.isFlying() && std::fabs(walker.getAltitude() - 3.0) < 0.1, "one notch up: 3 m above the ground");
        game.rise(12.0);
        run(game, 6.0);
        const double high = walker.getAltitude();
        check(high > 50.0 && high < 100.0, "twelve more: " + std::to_string(high) + " m");
        check(walker.flightSpeed() > 2.0 * walker.paceSpeed(), "the higher, the faster");
        // Straight over house 17, which stopped the visitor on the ground
        const House* h17 = world.findHouse(17);
        game.place(h17->m_east - 40.0 * h17->m_site.m_axisWidth.x, h17->m_north + 40.0 * h17->m_site.m_axisWidth.z,
            std::atan2(h17->m_site.m_axisWidth.x, -h17->m_site.m_axisWidth.z) * 180.0 / pi);
        game.rise(8.0);
        run(game, 5.0);
        game.setControls(ahead());
        double nearest = 1.0e9;
        for (int k = 0; k < 1200; ++k)
        {
            game.step(1.0 / 60.0);
            nearest = std::min(nearest, std::hypot(h17->m_east - walker.getEast(), h17->m_north - walker.getNorth()));
        }
        check(nearest < 2.0, "above the roofs the visitor flies straight over a house");
        // Coming down over a house, the visitor stays above its roof
        game.setControls(Controls());
        game.place(h17->m_east, h17->m_north, 0.0);
        game.rise(8.0);
        run(game, 4.0);
        game.land();
        run(game, 8.0);
        check(std::fabs(walker.getAltitude() - world.getClearance()) < 0.2, "landing on a house ends above its roof");
        // And over the pond above the water
        game.place(118927.0 - data.m_originEast, 575100.0 - data.m_originNorth, 0.0);
        game.rise(5.0);
        run(game, 3.0);
        game.land();
        run(game, 8.0);
        check(walker.isFlying() && walker.getAltitude() < 3.0, "landing on the pond ends just above the water");
        game.place(besideEast, besideNorth, 257.5);
        game.rise(6.0);
        run(game, 3.0);
        game.land();
        run(game, 8.0);
        check(!walker.isFlying() && walker.getAltitude() == 0.0, "landing on free ground ends on the ground");
        // Far out at sea the world ends
        game.rise(40.0);
        game.setControls(ahead());
        run(game, 600.0);
        check(terrain.contains(walker.getEast(), walker.getNorth()), "flying on and on, the visitor stays over the world");
        check(walker.eye().y > terrain.height(walker.getEast(), walker.getNorth()), "and above its ground");
        game.setControls(Controls());
        game.reset();
    }

    { // The picture
        const Scene& scene = game.getScene();
        const Mesh& mesh = scene.getMesh();
        const Vertex* v = mesh.data();
        check(mesh.vertexCount() > 500000, "the mesh holds the world: " + std::to_string(mesh.vertexCount()) + " vertices");
        check(Mesh::bytesPerVertex() == 28, "a vertex is a corner, a colour and a normal in 28 bytes");
        check(scene.flatVertexCount() > 0 && scene.waterVertexCount() > 0 && scene.waterVertexCount() % 3 == 0
            && scene.waterVertexCount() < scene.flatVertexCount() && scene.flatVertexCount() < mesh.vertexCount(),
            "water and roads last, the water first");
        check(std::all_of(v, v + mesh.vertexCount(), [](const Vertex& p)
            {
                return std::isfinite(p.x) && std::isfinite(p.y) && std::isfinite(p.z)
                    && std::isfinite(p.r) && std::isfinite(p.g) && std::isfinite(p.b);
            }), "all vertices are finite");
        { // The mesh holds no light: every corner says which way its surface faces
            double worst = 0.0;
            for (const Vec3& n : { Vec3(0.0, 1.0, 0.0), Vec3(0.0, -1.0, 0.0), Vec3(1.0, 0.0, 0.0), Vec3(0.0, 0.0, -1.0),
                normalize(Vec3(-0.3, 0.9, 0.2)), normalize(Vec3(0.5, -0.4, -0.7)), normalize(Vec3(-0.6, -0.01, 0.8)) })
            {
                Vertex packed;
                Mesh::packNormal(n, packed.nu, packed.nv);
                worst = std::max(worst, length(Mesh::normalOf(packed) - n));
            }
            check(worst < 1.0e-4, "a normal comes back out of its four bytes, at most " + std::to_string(worst) + " off");
            bool up = true;
            for (size_t k = 0; k < scene.groundVertexCount() + scene.seaVertexCount(); ++k)
            {
                up = up && Mesh::normalOf(v[k]).y > 0.0;
            }
            for (size_t k = mesh.vertexCount() - scene.flatVertexCount(); k < mesh.vertexCount(); ++k)
            {
                up = up && Mesh::normalOf(v[k]).y > 0.0;
            }
            check(up, "land, sea, water and roads face upwards");
        }
        const size_t trees = world.getData().m_trees.size();
        check(trees > 1000, "the trees of the AHN are in the world: " + std::to_string(trees));
        { // The trees take the time of year from the aerial photograph: all of them, or none when it is not there
            size_t withSeason = 0;
            for (const WorldData::TreeRecord& tree : world.getData().m_trees)
            {
                withSeason += tree.m_hasSeason ? 1 : 0;
            }
            check(withSeason == 0 || withSeason == trees, std::to_string(withSeason) + " trees have the colour of their crown");
        }
        { // What the triangles are made of: runs that begin on a triangle and follow each other; the land is plain,
          // the houses have brick, tiles and glass, the trees bark
            const std::vector<MaterialRun>& runs = mesh.getRuns();
            bool sound = !runs.empty() && runs.front().first == 0 && runs.front().material == (std::uint32_t) Material::Plain;
            std::vector<size_t> vertices((size_t) Material::Shells + 1, 0);
            for (size_t k = 0; k < runs.size() && sound; ++k)
            {
                const size_t end = k + 1 < runs.size() ? runs[k + 1].first : mesh.vertexCount();
                sound = runs[k].first % 3 == 0 && runs[k].first < end && runs[k].material < vertices.size()
                    && (k == 0 || runs[k].material != runs[k - 1].material);
                if (sound)
                {
                    vertices[runs[k].material] += end - runs[k].first;
                }
            }
            const size_t treesFrom = mesh.vertexCount() - scene.flatVertexCount() - scene.treeVertexCount();
            bool barkInTrees = true;
            bool landPlain = true;
            for (size_t k = 0; k < runs.size() && sound; ++k)
            {
                const bool inTrees = runs[k].first >= treesFrom && runs[k].first < treesFrom + scene.treeVertexCount();
                barkInTrees = barkInTrees && ((runs[k].material == (std::uint32_t) Material::Bark) == inTrees);
                landPlain = landPlain && (runs[k].first >= scene.groundVertexCount() + scene.seaVertexCount() || runs[k].material == 0);
            }
            check(sound && barkInTrees && landPlain && vertices[(size_t) Material::Brick] > 0
                && vertices[(size_t) Material::RoofTile] > 0 && vertices[(size_t) Material::Thatch] > 0
                && vertices[(size_t) Material::Boards] > 0 && vertices[(size_t) Material::Slate] > 0 && vertices[(size_t) Material::PaleBrick] > 0 && vertices[(size_t) Material::PaintedBrick] > 0 && vertices[(size_t) Material::MixedBrick] > 0
                && vertices[(size_t) Material::Planks] > 0 && vertices[(size_t) Material::Asphalt] > 0
                && vertices[(size_t) Material::Pavers] > 0 && vertices[(size_t) Material::Shells] > 0
                && vertices[(size_t) Material::Glass] > 0 && vertices[(size_t) Material::Bark] == scene.treeVertexCount(),
                "every triangle has a material: " + std::to_string(runs.size()) + " runs, brick "
                + std::to_string(vertices[(size_t) Material::Brick]) + ", tiles " + std::to_string(vertices[(size_t) Material::RoofTile])
                + ", thatch " + std::to_string(vertices[(size_t) Material::Thatch]) + ", boards " + std::to_string(vertices[(size_t) Material::Boards])
                + ", slate " + std::to_string(vertices[(size_t) Material::Slate]) + ", glass " + std::to_string(vertices[(size_t) Material::Glass])
                + " vertices");
        }
        { // The crowns are sprays: every tree has some, each a card of a sound size that faces outwards
            const std::vector<Spray>& sprays = scene.getSprays();
            bool sound = true;
            size_t bare = 0;
            for (const Spray& spray : sprays)
            {
                const double along = std::sqrt((double) spray.ax * spray.ax + spray.ay * spray.ay + spray.az * spray.az);
                const double across = std::sqrt((double) spray.sx * spray.sx + spray.sy * spray.sy + spray.sz * spray.sz);
                const double facing = std::sqrt((double) spray.nx * spray.nx + spray.ny * spray.ny + spray.nz * spray.nz);
                const double square = ((double) spray.ax * spray.sx + spray.ay * spray.sy + spray.az * spray.sz) / (along * across);
                sound = sound && std::isfinite(spray.x + spray.y + spray.z) && along > 0.5 && along < 8.0
                    && across > 0.2 && across < 4.0 && std::fabs(facing - 1.0) < 1e-3 && std::fabs(square) < 1e-3
                    && (spray.kind == 0.0f || spray.kind == 1.0f || spray.kind == 2.0f);
                bare += spray.kind == 1.0f ? 1 : 0;
            }
            check(sprays.size() >= 7 * trees && sound, "the crowns of the trees are sprays: " + std::to_string(sprays.size())
                + ", of which bare: " + std::to_string(bare));
        }
        check(scene.treeVertexCount() >= 36 * trees && scene.treeVertexCount() % 3 == 0
            && scene.groundVertexCount() + scene.seaVertexCount() + scene.treeVertexCount() + scene.flatVertexCount()
                < mesh.vertexCount(),
            "the trees are drawn, just before the water and the roads: " + std::to_string(scene.treeVertexCount())
            + " vertices");
        { // The land comes first and holds no sea, which follows it
            const size_t to = scene.groundVertexCount();
            const size_t seaEnd = to + scene.seaVertexCount();
            const auto colour = [&](size_t k) { return Color(v[k].r, v[k].g, v[k].b); };
            const Color sea = colour(to);
            bool seaInLand = false;
            for (size_t k = 0; k < to; ++k)
            {
                const Color c = colour(k);
                seaInLand = seaInLand || (c.r == sea.r && c.g == sea.g && c.b == sea.b);
            }
            bool seaIsSea = scene.seaVertexCount() > 0 && scene.seaVertexCount() % 3 == 0;
            for (size_t k = to; k < seaEnd; ++k)
            {
                const Color c = colour(k);
                seaIsSea = seaIsSea && v[k].y == 0.0f && c.r == sea.r && c.g == sea.g && c.b == sea.b;
            }
            check(scene.groundVertexCount() > 100000 && scene.groundVertexCount() % 3 == 0 && !seaInLand,
                "the land first, without sea: " + std::to_string(scene.groundVertexCount()) + " vertices");
            check(seaIsSea, "the sea after it, level at 0 m NAP: " + std::to_string(scene.seaVertexCount()) + " vertices");
            check(scene.getTileContrast() > 0.0 && scene.getTileContrast() < 0.1, "the page draws faint tiles on the land");
        }
        // The lighthouse stands on its dune, its top near 54 m NAP
        double top = 0.0;
        for (size_t k = 0; k < mesh.vertexCount(); ++k)
        {
            if (std::hypot(v[k].x - data.m_lighthouseEast, -v[k].z - data.m_lighthouseNorth) < 10.0)
            {
                top = std::max(top, (double) v[k].y);
            }
        }
        check(top > 50.0 && top < 60.0, "the lighthouse reaches " + std::to_string(top) + " m NAP");
        // Only the sea starts a beach: the polder below 0 m NAP is meadow, the beach by the lighthouse sand
        const Color polder = groundColourAt(scene, 499.5, 49.5);
        check(polder.g > polder.r, "the polder in the south-east is drawn green, not as beach");
        const Color sand = groundColourAt(scene, 666.0, 2814.0);
        check(sand.r > sand.g, "the beach by the lighthouse is drawn as sand");
        // The ground shows no tiles: on either side of the edge between two tiles of the park it looks the same
        const TerrainLevel& park = game.getWorld().getTerrain().getLevel(0);
        double jump = 0.0;
        for (size_t k = 1; k < 40; ++k)
        {
            const double edge = park.getWest() + (double) (7 * k) * park.getCell();
            const double north = park.getSouth() + (7.5 * (double) k + 0.5) * park.getCell();
            const Color west = groundColourAt(scene, edge - 0.01, north);
            const Color east = groundColourAt(scene, edge + 0.01, north);
            jump = std::max(jump, (double) std::max(std::fabs(west.r - east.r), std::max(std::fabs(west.g - east.g), std::fabs(west.b - east.b))));
        }
        check(jump < 0.01, "the ground runs on across the edges of the tiles, at most " + std::to_string(jump) + " apart");
        const Mat4 matrix = scene.viewProjection(game.getWalker(), 1.6);
        check(std::all_of(matrix.m, matrix.m + 16, [](float x) { return std::isfinite(x); }), "the view is finite");
        check(scene.nearPlane(game.getWalker()) > 0.0 && scene.nearPlane(game.getWalker()) < 10.0 && scene.getFar() > 10000.0,
            "the picture reaches from close by to the horizon");
        const std::string hud = game.hudString();
        check(std::count(hud.begin(), hud.end(), '|') == 10, "the HUD has eleven fields: " + hud);
    }

    std::cout << (failures == 0 ? "All tests passed" : "Tests failed: " + std::to_string(failures)) << std::endl;
    return failures == 0 ? 0 : 1;
}
