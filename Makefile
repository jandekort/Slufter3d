# Slufter3D - build file
#   make test     native unit tests (any C++17 compiler) and the checks of data/
#   make wasm     docs/slufter.wasm (needs Emscripten, see README.md)
#   make smoke    a short visit through the built docs/slufter.wasm (needs Node)
#   make serve    local web server on http://localhost:8000
#   make houses   regenerate data/houses.json from raw/ (needs Python, see tools/make_houses.py)
#   make trees    regenerate data/trees.json from raw/ (needs Python, see tools/make_trees.py)
#   make oldpark  regenerate data/old_park.json from raw/topotijdreis and raw/park_brochures (needs Python, see tools/make_old_park.py)
#   make world    regenerate the ground, docs/data/world.bin and the pictures over the ground from raw/ and data/ (needs Python)
#   make aerial   fetch the aerial photograph into raw/aerial/, once (needs Python and the network, see tools/fetch_aerial.py)
#   make textures fetch photographs of sand and grass into raw/textures/, once (needs Python and the network, see tools/fetch_textures.py)

EMXX ?= em++
CXX  ?= c++

MODELS := core/Mesh.cpp $(wildcard models/*.cpp)
APP := src/WorldData.cpp src/Terrain.cpp src/Reception.cpp src/World.cpp src/Walker.cpp src/Scene.cpp src/Game.cpp
HEADERS := $(wildcard core/*.h) $(wildcard models/*.h) $(wildcard src/*.h)
INCLUDES := -Icore -Imodels -Isrc

WASM_FLAGS := -std=c++17 -O2 -Wall -Wextra -fno-exceptions -fno-rtti \
	-sSTANDALONE_WASM --no-entry -sALLOW_MEMORY_GROWTH=1 -sINITIAL_MEMORY=134217728

.PHONY: all test wasm smoke serve houses trees oldpark world sprays materials aerial textures clean

all: test wasm

build/test_models: $(MODELS) tests/test_models.cpp $(HEADERS)
	@mkdir -p build
	$(CXX) -std=c++17 -O2 -Wall -Wextra $(INCLUDES) $(MODELS) tests/test_models.cpp -o $@

build/test_world: $(MODELS) $(APP) tests/test_world.cpp $(HEADERS)
	@mkdir -p build
	$(CXX) -std=c++17 -O2 -Wall -Wextra $(INCLUDES) $(MODELS) $(APP) tests/test_world.cpp -o $@

test: build/test_models build/test_world
	./build/test_models
	./build/test_world
	python3 tools/check_data.py

wasm: docs/slufter.wasm

docs/slufter.wasm: $(MODELS) $(APP) src/wasm_api.cpp $(HEADERS)
	$(EMXX) $(WASM_FLAGS) $(INCLUDES) $(MODELS) $(APP) src/wasm_api.cpp -o $@

smoke:
	node tests/smoke.mjs

serve:
	python3 -m http.server 8000 --directory docs

houses:
	python3 tools/make_houses.py

# THRESHOLD: lower than this above the ground is not a tree [m]
THRESHOLD ?= 1.0
trees:
	python3 tools/make_trees.py --threshold $(THRESHOLD)

oldpark:
	python3 tools/make_old_park.py
	python3 tools/check_old_park_photos.py

aerial:
	python3 tools/fetch_aerial.py

textures:
	python3 tools/fetch_textures.py

# The picture of the sprays of the trees: drawn, not fetched
sprays:
	python3 tools/make_sprays.py

# The patterns of brick, tiles, thatch, boards, slate and bark: drawn, not fetched
materials:
	python3 tools/make_materials.py

world:
	python3 tools/make_terrain.py
	python3 tools/pack_world.py
	python3 tools/pack_ground.py
	python3 tools/make_sprays.py
	python3 tools/make_materials.py

clean:
	rm -rf build
