// Slufter3D - browser platform layer: loads the WebAssembly program and the world file, feeds it input,
// draws its mesh with three.js, under a sun and a sky, and shows where the visitor is.
// Author: Jan de Kort
// Created: 2026-11-16
import * as THREE from "three";
import { Sky } from "three/addons/objects/Sky.js";

(function () {
    const VERTEX_BYTES = 28;    // six floats and two shorts, see core/Mesh.h
    const SPRAY_FLOATS = 16;    // see models/Spray.h
    const LOOK_RATE = 0.0035;   // radians per pixel dragged
    const WIDE_LENS = 68.0;     // the view the visit starts with, from top to bottom [deg]
    const WHEEL_NOTCH = 100.0;  // wheel movement that counts as one step higher or lower
    const MAX_PIXEL_RATIO = 2.0;
    const TILES_FADE = [300.0, 600.0];  // the tiles on the ground fade out over these distances [m]
    const PHONE = window.matchMedia("(pointer: coarse)").matches;   // true->a finger points, and the chip is small

    // The light. The world holds colours and normals; the page lights them. A light of 1 shows a surface that
    // faces it in its own colour; the picture is taken at EXPOSURE, which the sky of three.js is made for.
    const EXPOSURE = 0.5;
    // The clear day: the sun stands in the south-south-west, 27 degrees high, as it did when the aerial
    // photograph was taken, an afternoon early in spring. The shadows in the photograph and the shadows drawn
    // here then fall the same way. Found by casting shadows from the AHN and comparing them with the
    // photograph of 2026. Azimuth from north over east [deg]
    const SUN = { azimuth: 213.0, elevation: 27.0, color: [1.0, 0.96, 0.88], light: 1.15 };
    const TODAY = 3;            // the era of the aerial photograph
    const BEFORE_1993 = 2;      // the eras below this one are those of the old park
    // The photograph has the light of its own day in it: its sunlit ground and its shadows. So under it the
    // ground takes no drawn shadows, and its colours are divided by the light that falls on level ground, which
    // then shows as in the photograph, times PHOTO_GAIN. The roads of the mesh are left out: the photograph
    // shows them, with their shadows.
    const PHOTO_GAIN = 1.0;
    // Grain on the ground close by: the pixels of the photograph are 25 cm. sizes: the grain repeats every so
    // many metres, twice, which makes its specks 1 to 5 cm and 4 to 30 cm wide; strength: how much lighter
    // and darker it makes the ground at most; fade: it fades out between these distances [m]
    // Grass: tufts of marram stand on the ground of the park around the visitor, where data/ground_grass.png
    // says the dunes are grown over. side: the tufts fill a square of this many places a side, spacing metres
    // apart, a little ahead of the visitor; blades: to a tuft; height: of a tuft, from and to [m]; width: of a
    // blade at its foot [m], more further away so that it stays about a pixel wide
    // A tuft has the colour of the ground it stands on: of the photograph, or, when that is not shown, of the
    // mesh, and then the drawn shadows fall on it as on the ground.
    // cover: the part of the places that have a tuft where the dunes are fully grown over, evenly spread
    // fade: the tufts get lower over the part of the reach beyond this part of it. plain: where no photograph is
    // shown, the edge of the grass shows against the plain ground: the tufts stand this much wider apart, so that
    // the same number of them reaches that much further, and they fade over more of the reach
    const GRASS = Object.assign({ cover: 0.8, fade: 0.65, plain: { wider: 4.0 / 3.0, fade: 0.5 } },
        PHONE ? { side: 60, spacing: 0.6, blades: 8, height: [0.35, 0.85], width: 0.028 }
            : { side: 104, spacing: 0.45, blades: 11, height: [0.35, 0.85], width: 0.022 });
    // Photographs of sand and of dry grass from close by lie over the ground near the visitor: sand where the
    // aerial photograph is light (bare sand, shells, paving), grass where it is darker; without the aerial
    // photograph, sand where the mesh is the colour of sand. They only make the colours lighter and darker. strength: how much of that is taken over; again: each is laid a
    // second time, turned and this many times larger, so that it shows less that it repeats; sand: the ground
    // is all grass where the aerial photograph is darker than the first of these, all sand where it is lighter
    // than the second (as light, 0 to 1)
    const TEXTURE = { strength: 0.85, again: 3.7, sand: [0.40, 0.60] };
    const DETAIL = { sizes: [3.0, 17.0], strength: 0.5, fade: [12.0, 80.0] };
    // The shadows of the sun lie in a square around the visitor, drawn on a map of mapSize pixels a side. reach:
    // half the side of the square on the ground [m]; it doubles as often as needed to hold perAltitude metres
    // for every metre the visitor flies up. The square moves on in steps of an eighth of its reach, and the
    // shadows are drawn again only then.
    const SHADOW = { reach: 120.0, perAltitude: 2.5, doublings: 3, mapSize: PHONE ? 2048 : 4096 };
    // The world is cut into squares of this side [m], each drawn only when it is in view
    // The crowns of the trees are sprays: cards with a picture of twigs and needles, see tools/make_sprays.py.
    // every: a phone draws one spray in two, each that much larger; solid: a spot of a card is drawn when the
    // picture is at least this solid there, close by and far away, where thin needles would else fade to nothing,
    // over these distances [m]; shadow: the same for the shadow a crown casts
    const SPRAYS = Object.assign({ file: "data/tree_sprays.png", solid: [0.5, 0.2], over: [25.0, 220.0], shadow: 0.35 },
        PHONE ? { every: 2, larger: 1.25 } : { every: 1, larger: 1.0 });
    // What a face is made of, see core/Material.h, and the patterns of the materials, see tools/make_materials.py.
    // relief: how deep the dark of a pattern lies when it is black against white [m]; glass: how smooth the
    // panes are, how strongly they mirror what is around them, and the colour on the screen, on a clear day, of
    // the land they see in it below the horizon
    const MATERIALS = 15;
    const ROAD_FROM = 12;       // from this material on: those of roads, which lie flat
    const BARK = 6;
    const GLASS = 7;
    const PATTERNS = { index: "data/materials.json", relief: 0.03, glass: { roughness: 0.06, ior: 1.5, mirror: 0.35, land: [0.33, 0.32, 0.26] } };
    // Roads drawn over the aerial photograph (the Roads button): this solid, so that the photograph shows through a little
    const ROADS = { over: 0.7 };
    const CELL = { ground: 480.0, objects: 120.0, trees: 120.0, flat: 240.0 };
    // Weather. fog: distance over which the land fades into the haze [m], null->as the world says;
    // haze: its colour on the screen; sky and ground: the light from above and from below on the day's scale;
    // grey: part of the colour taken away, tint: what is left is multiplied by this, as on a photograph.
    // The day has the sky of three.js, with the sun and fair-weather clouds; the others a plain sky from
    // horizon to zenith, and no sun, so no shadows.
    const WEATHERS = {
        day:      { fog: null,   haze: [0.66, 0.76, 0.87], sun: true,
                    sky: [0.50, 0.60, 0.78], skyLight: 0.85, ground: [0.42, 0.38, 0.28], tint: [1.0, 1.0, 1.0], grey: 0.0 },
        fog:      { fog: 90.0,   haze: [0.80, 0.81, 0.82], zenith: [0.80, 0.81, 0.82], sun: false,
                    sky: [1.0, 1.0, 1.0], skyLight: 1.0, ground: [0.62, 0.62, 0.62], tint: [0.98, 0.99, 1.00], grey: 0.30 },
        overcast: { fog: 2500.0, haze: [0.72, 0.74, 0.77], zenith: [0.80, 0.82, 0.85], sun: false,
                    sky: [1.0, 1.0, 1.0], skyLight: 1.0, ground: [0.55, 0.55, 0.55], tint: [0.85, 0.87, 0.90], grey: 0.35 },
        // The blue hour after sunset: a soft blue sky, the land dark, almost grey, with a blue cast, a third as
        // bright as the sky, fading into blue haze; matched to a photograph of the Wadden coast
        bluehour: { fog: 1800.0, haze: [0.42, 0.50, 0.82], zenith: [0.27, 0.40, 0.82], sun: false,
                    sky: [1.0, 1.0, 1.0], skyLight: 1.0, ground: [0.55, 0.55, 0.55], tint: [0.44, 0.44, 0.62], grey: 0.70 }
    };

    const canvas = document.getElementById("canvas");
    const hud = {
        where: document.getElementById("where"),
        house: document.getElementById("house"),
        error: document.getElementById("error")
    };
    const paceButtons = document.querySelectorAll("#panel button[data-pace]");
    // A choice of the settings: a row of buttons, the one chosen lit. Returns what sets it and what steps it on
    function choice(name, chosen) {
        const buttons = Array.from(document.querySelectorAll('#panel [data-choice="' + name + '"] button'));
        const values = buttons.map(function (button) { return button.dataset.value; });
        let current = values[0];
        function set(value, quiet) {
            current = String(value);
            buttons.forEach(function (button) { button.classList.toggle("on", button.dataset.value === current); });
            if (!quiet) {
                chosen(current);
            }
        }
        buttons.forEach(function (button) {
            button.addEventListener("click", function () {
                set(button.dataset.value);
                button.blur();      // so that the keys walk again
            });
        });
        return { set: set, next: function () { set(values[(values.indexOf(current) + 1) % values.length]); } };
    }
    const settings = document.getElementById("settings");
    const settingsButton = document.getElementById("settingsButton");
    const numberInput = document.getElementById("number");
    const keys = { ahead: false, back: false, left: false, right: false, stepLeft: false, stepRight: false,
        up: false, down: false };

    const loading = document.getElementById("loading");
    function fail(text) {
        loading.hidden = true;
        hud.error.textContent = text;
    }

    // Input
    const keyMap = {
        ArrowUp: "ahead", KeyW: "ahead",
        ArrowDown: "back", KeyS: "back",
        ArrowLeft: "left", KeyA: "left",
        ArrowRight: "right", KeyD: "right",
        KeyQ: "stepLeft", KeyE: "stepRight",
        Space: "up", KeyC: "down"
    };
    let resetRequested = false;
    let gotoRequested = 0;
    let pace = 2;            // 1->slow (20 km/h), 2->fast (50 km/h)
    let paceChanged = true;
    let lookTurn = 0.0;
    let lookLift = 0.0;
    let riseNotches = 0.0;   // steps higher (+) or lower (-) asked for since the last frame
    let landRequested = false;
    let lens = WIDE_LENS;    // the angle the picture spans from top to bottom [deg]
    let lensChanged = false;

    function setPace(value) {
        pace = value;
        paceChanged = true;
        paceButtons.forEach(function (button) {
            button.classList.toggle("on", Number(button.dataset.pace) === pace);
        });
    }
    function requestGoto() {
        const number = parseInt(numberInput.value, 10);
        if (number > 0) {
            gotoRequested = number;
        }
        numberInput.blur();
    }
    paceButtons.forEach(function (button) {
        button.addEventListener("click", function () { setPace(Number(button.dataset.pace)); });
    });
    document.getElementById("go").addEventListener("click", requestGoto);
    numberInput.addEventListener("keydown", function (event) {
        if (event.code === "Enter" || event.code === "NumpadEnter") {
            requestGoto();
        }
        event.stopPropagation();
    });
    numberInput.addEventListener("keyup", function (event) { event.stopPropagation(); });

    window.addEventListener("keydown", function (event) {
        if (keyMap[event.code]) {
            keys[keyMap[event.code]] = true;
            event.preventDefault();
        } else if (event.code === "KeyR") {
            resetRequested = true;
        } else if (event.code === "KeyL") {
            landRequested = true;
        } else if (event.code === "KeyT") {
            toggleTrees();
        } else if (event.code === "KeyG") {
            toggleTiles();
        } else if (event.code === "KeyP") {
            toggleAerial();
        } else if (event.code === "KeyO") {
            toggleRoads();
        } else if (event.code === "KeyM") {
            toggleGrass();
        } else if (event.code === "KeyF") {
            nextWeather();
        } else if (event.code === "KeyZ") {
            lensChoice.next();
        } else if (/^Digit[1-2]$/.test(event.code)) {
            setPace(Number(event.code.slice(5)));   // 1->slow, 2->fast
        }
    });
    window.addEventListener("keyup", function (event) {
        if (keyMap[event.code]) {
            keys[keyMap[event.code]] = false;
            event.preventDefault();
        }
    });
    window.addEventListener("blur", function () {
        Object.keys(keys).forEach(function (name) { keys[name] = false; });
    });
    // Flying: the wheel, or the buttons of the panel
    canvas.addEventListener("wheel", function (event) {
        event.preventDefault();
        riseNotches -= event.deltaY / WHEEL_NOTCH;
    }, { passive: false });
    // A press on higher or lower is a step; holding it keeps climbing, as Space and C do. Taken at the press
    // itself, so that a phone cannot turn it into a selection; a click without a pointer is the keyboard.
    function climbButton(button, notch, key) {
        button.addEventListener("pointerdown", function (event) {
            event.preventDefault();
            riseNotches += notch;
            keys[key] = true;
            button.setPointerCapture(event.pointerId);
        });
        const release = function () { keys[key] = false; };
        button.addEventListener("pointerup", release);
        button.addEventListener("pointercancel", release);
        button.addEventListener("lostpointercapture", release);
        button.addEventListener("click", function (event) {
            if (event.detail === 0) {
                riseNotches += notch;
            }
        });
    }
    climbButton(document.getElementById("up"), 1.0, "up");
    climbButton(document.getElementById("down"), -1.0, "down");
    // Trees and tiles: a button each, lit while they are shown
    const treesButton = document.getElementById("trees");
    let showTrees = true;    // true->the trees are drawn; on at the start, phones draw them smoothly
    function toggleTrees() {
        showTrees = !showTrees;
        treesButton.classList.toggle("on", showTrees);
        treesButton.setAttribute("aria-pressed", String(showTrees));
    }
    const tilesButton = document.getElementById("tiles");
    let showTiles = false;   // true->the tiles of the park's grid are drawn on the land
    function toggleTiles() {
        showTiles = !showTiles;
        tilesButton.classList.toggle("on", showTiles);
        tilesButton.setAttribute("aria-pressed", String(showTiles));
    }
    const aerialButton = document.getElementById("aerial");
    let showAerial = true;   // true->the aerial photograph lies on the ground of today
    function toggleAerial() {
        showAerial = !showAerial;
        aerialButton.classList.toggle("on", showAerial);
        aerialButton.setAttribute("aria-pressed", String(showAerial));
    }
    const roadsButton = document.getElementById("roads");
    let showRoads = false;   // true->the roads are drawn over the aerial photograph too, not quite solid
    function toggleRoads() {
        showRoads = !showRoads;
        roadsButton.classList.toggle("on", showRoads);
        roadsButton.setAttribute("aria-pressed", String(showRoads));
    }
    const grassButton = document.getElementById("grass");
    let showGrass = true;    // true->tufts of grass stand on the dunes of today, around the visitor
    function toggleGrass() {
        showGrass = !showGrass;
        grassButton.classList.toggle("on", showGrass);
        grassButton.setAttribute("aria-pressed", String(showGrass));
    }
    [[treesButton, toggleTrees, showTrees], [grassButton, toggleGrass, showGrass], [tilesButton, toggleTiles, showTiles],
        [aerialButton, toggleAerial, showAerial], [roadsButton, toggleRoads, showRoads]].forEach(function (entry) {
        entry[0].classList.toggle("on", entry[2]);
        entry[0].setAttribute("aria-pressed", String(entry[2]));
        entry[0].addEventListener("click", function () {
            entry[1]();
            entry[0].blur();    // so that the keys walk again
        });
    });
    let weather = "day";     // a name of WEATHERS
    const weatherChoice = choice("weather", function (value) { weather = value; });
    function nextWeather() {
        weatherChoice.next();
    }
    weatherChoice.set(weather);
    document.getElementById("land").addEventListener("click", function () { landRequested = true; });
    // The lens: a longer one sees less, larger, as the photographs of the old park do
    const lensChoice = choice("lens", function (value) {
        lens = Number(value);
        lensChanged = true;
    });
    lensChoice.set(WIDE_LENS, true);
    // Settings: what is not needed all the time opens and closes under its button
    settingsButton.addEventListener("click", function () {
        settings.hidden = !settings.hidden;
        settingsButton.classList.toggle("on", !settings.hidden);
        settingsButton.setAttribute("aria-expanded", String(!settings.hidden));
    });

    document.querySelectorAll("button[data-key]").forEach(function (button) {
        const name = button.dataset.key;
        const set = function (down) {
            return function (event) {
                event.preventDefault();
                keys[name] = down;
            };
        };
        button.addEventListener("pointerdown", set(true));
        button.addEventListener("pointerup", set(false));
        button.addEventListener("pointercancel", set(false));
        button.addEventListener("pointerleave", set(false));
    });

    // No selection of text and no long-press menu, which on a phone would take the press away from a button;
    // only the house number field and links keep them
    function keepsSelection(target) {
        const element = target instanceof Element ? target : target.parentElement;
        return element !== null && element.closest("input, a") !== null;
    }
    ["selectstart", "contextmenu"].forEach(function (type) {
        document.addEventListener(type, function (event) {
            if (!keepsSelection(event.target)) {
                event.preventDefault();
            }
        });
    });

    // Dragging over the picture turns the head
    let dragging = -1;
    let dragX = 0;
    let dragY = 0;
    canvas.addEventListener("pointerdown", function (event) {
        dragging = event.pointerId;
        dragX = event.clientX;
        dragY = event.clientY;
        canvas.setPointerCapture(event.pointerId);
        canvas.style.cursor = "grabbing";
    });
    canvas.addEventListener("pointermove", function (event) {
        if (event.pointerId === dragging) {
            const rate = LOOK_RATE * lens / WIDE_LENS;       // through a long lens the picture turns as far as the hand
            lookTurn -= (event.clientX - dragX) * rate;      // the picture follows the hand
            lookLift += (event.clientY - dragY) * rate;
            dragX = event.clientX;
            dragY = event.clientY;
        }
    });
    const endDrag = function (event) {
        if (event.pointerId === dragging) {
            dragging = -1;
            canvas.style.cursor = "grab";
        }
    };
    canvas.addEventListener("pointerup", endDrag);
    canvas.addEventListener("pointercancel", endDrag);

    // The picture: three.js draws on the canvas
    let renderer = null;
    try {
        renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: false, powerPreference: "high-performance" });
    } catch (error) {
        fail("WebGL 2 is not available in this browser");
        return;
    }
    renderer.toneMapping = THREE.NeutralToneMapping;    // colours keep their hue; only the brightest are held back
    renderer.toneMappingExposure = EXPOSURE;
    renderer.shadowMap.enabled = true;
    const scene = new THREE.Scene();
    scene.matrixAutoUpdate = false;
    scene.fog = new THREE.FogExp2(0xffffff, 0.0);
    const camera = new THREE.PerspectiveCamera(WIDE_LENS, 1.0, 0.15, 60000.0);

    // Light from the sun, with shadows, and from the sky above and the ground below
    const sun = new THREE.DirectionalLight();
    const sunTowards = new THREE.Vector3();     // unit vector from the land to the sun
    {
        const azimuth = SUN.azimuth * Math.PI / 180.0;
        const elevation = SUN.elevation * Math.PI / 180.0;
        sunTowards.set(Math.sin(azimuth) * Math.cos(elevation), Math.sin(elevation), -Math.cos(azimuth) * Math.cos(elevation));
        sun.color.setRGB(SUN.color[0], SUN.color[1], SUN.color[2]);
        sun.intensity = SUN.light * Math.PI / EXPOSURE;
        sun.castShadow = true;
        sun.shadow.mapSize.set(SHADOW.mapSize, SHADOW.mapSize);
        sun.shadow.autoUpdate = false;
        scene.add(sun);
        scene.add(sun.target);
    }
    const skyLight = new THREE.HemisphereLight();
    scene.add(skyLight);

    // The sky of the clear day, and the plain sky of the other weathers: a dome around the eye
    const sky = new Sky();
    sky.scale.setScalar(40000.0);
    sky.frustumCulled = false;
    sky.material.uniforms.sunPosition.value.copy(sunTowards);
    sky.material.uniforms.rayleigh.value = 1.6;
    sky.material.uniforms.mieCoefficient.value = 0.004;
    sky.material.uniforms.mieDirectionalG.value = 0.8;
    sky.material.uniforms.cloudCoverage.value = 0.24;
    sky.material.uniforms.cloudDensity.value = 0.45;
    sky.material.uniforms.cloudElevation.value = 0.55;
    scene.add(sky);
    const dome = new THREE.Mesh(new THREE.SphereGeometry(1.0, 32, 24), new THREE.ShaderMaterial({
        uniforms: { uLow: { value: new THREE.Color() }, uHigh: { value: new THREE.Color() }, uLinear: { value: 0.0 } },
        vertexShader:
            "varying vec3 vWay;" +
            "void main() { vWay = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
        // From 0.12 rad below the horizon to the zenith, the colours close together near the horizon. uLinear:
        // 0->the colours as they show on the screen, 1->as light, for the mirror image in the water
        fragmentShader:
            "uniform vec3 uLow; uniform vec3 uHigh; uniform float uLinear;" +
            "varying vec3 vWay;" +
            "void main() {" +
            "    float t = sqrt(clamp((asin(clamp(normalize(vWay).y, -1.0, 1.0)) + 0.12) / 1.6907963, 0.0, 1.0));" +
            "    vec3 color = mix(uLow, uHigh, sqrt(clamp(1.6 * t, 0.0, 1.0)));" +
            "    gl_FragColor = vec4(mix(color, pow(color, vec3(2.2)) / " + EXPOSURE.toFixed(3) + ", uLinear), 1.0);" +
            "}",
        side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false, toneMapped: false
    }));
    dome.scale.setScalar(30000.0);
    dome.frustumCulled = false;
    dome.renderOrder = -1;
    scene.add(dome);
    // What the water mirrors: the sky of the weather, without the disc of the sun
    const pmrem = new THREE.PMREMGenerator(renderer);
    let mirrored = [];
    // What a window mirrors below the horizon: land, where water, which only mirrors upwards, needs none
    const land = new THREE.Mesh(new THREE.SphereGeometry(5000.0, 24, 6, 0.0, 2.0 * Math.PI, 0.5 * Math.PI, 0.5 * Math.PI),
        new THREE.MeshBasicMaterial({ side: THREE.BackSide, fog: false, toneMapped: false }));
    // clear: true->the sky with its clouds, false->the dome of the weather; haze: the colour of the weather on
    // the screen, which says how light the land is
    function mirrorSky(clear, haze) {
        const around = new THREE.Scene();
        const shown = clear ? sky : dome;
        sky.material.uniforms.showSunDisc.value = 0;
        dome.material.uniforms.uLinear.value = 1.0;
        shown.position.set(0.0, 0.0, 0.0);
        shown.updateMatrixWorld(true);
        around.add(shown);
        const skyOnly = pmrem.fromScene(around, 0.0, 10.0, 100000.0);
        // The land is as light as the weather: that of a clear day, by how light the haze is
        const day = WEATHERS.day.haze;
        const lightness = (haze[0] + haze[1] + haze[2]) / (day[0] + day[1] + day[2]);
        const colour = PATTERNS.glass.land.map(function (c) { return Math.pow(c * lightness, 2.2) / EXPOSURE; });
        land.material.color.setRGB(colour[0], colour[1], colour[2]);
        around.add(land);
        const withLand = pmrem.fromScene(around, 0.0, 10.0, 100000.0);
        scene.add(shown);
        sky.material.uniforms.showSunDisc.value = 1;
        dome.material.uniforms.uLinear.value = 0.0;
        mirrored.forEach(function (target) { target.dispose(); });
        mirrored = [skyOnly, withLand];
        [[materials.sea, skyOnly], [materials.water, skyOnly], [materials.glass, withLand]].forEach(function (pair) {
            pair[0].envMap = pair[1].texture;
            pair[0].needsUpdate = true;
        });
    }

    // Surfaces. Every material is finished the same way: its colours come as they show on a screen and are
    // made light here; a face seen from behind is lit from behind; the weather takes colour away and tints
    // what is left; and the land fades into the haze evenly with distance. The land gets its tiles as well.
    const grade = { uGrey: { value: 0.0 }, uTint: { value: new THREE.Color(1.0, 1.0, 1.0) } };
    // The pictures over the ground, see tools/pack_ground.py: the aerial photograph over each of the three
    // grids, finest first, and the fine relief of the park. Each is 0 until its picture has come in
    const COVERS = 3;
    const cover = { uCoverArea: { value: [new THREE.Vector4(0.0, 0.0, 1.0, 1.0), new THREE.Vector4(0.0, 0.0, 1.0, 1.0),
            new THREE.Vector4(0.0, 0.0, 1.0, 1.0)] },             // west, south, east and north of each [m]
        uRelief: { value: null }, uReliefOn: { value: 0.0 },
        uPhoto0: { value: null }, uPhoto1: { value: null }, uPhoto2: { value: null },
        uPhotoOn: { value: new THREE.Vector3(0.0, 0.0, 0.0) },   // of each photograph: 1->shown
        uPhotoGain: { value: new THREE.Vector3(PHOTO_GAIN, PHOTO_GAIN, PHOTO_GAIN) },
        uSand: { value: null }, uGrassy: { value: null },
        uTextureOn: { value: new THREE.Vector2(0.0, 0.0) },       // sand and grass: 0->not there or not shown
        uSandFrom: { value: new THREE.Vector2(TEXTURE.sand[0], TEXTURE.sand[1]) },
        uTextureSize: { value: new THREE.Vector2(2.0, 2.0) },     // of the sand and of the grass [m]
        uTextureAgain: { value: TEXTURE.again },
        uDetail: { value: null }, uDetailOn: { value: 0.0 },
        uDetailSizes: { value: new THREE.Vector2(DETAIL.sizes[0], DETAIL.sizes[1]) },
        uDetailFade: { value: new THREE.Vector2(DETAIL.fade[0], DETAIL.fade[1]) } };
    const tile = { uTileOrigin: { value: new THREE.Vector2() },   // corner of a tile near the eye, east and north [m]
        uTileArea: { value: new THREE.Vector4() },                // west, south, east and north of the grid with the tiles [m]
        uTileSize: { value: 1.0 },                                // [m]
        uTileContrast: { value: 0.0 },                            // 0->no tiles
        uTileFade: { value: new THREE.Vector2(TILES_FADE[0], TILES_FADE[1]) } };
    // The patterns of the materials: one picture with a layer for each, none until it has come in. Of every
    // material: its layer, or -1; the size of its pattern on a wall, across and up [m]; how deep its relief is
    const pattern = { uMaterials: { value: null }, uPatterns: { value: 0.0 },
        uLayerOf: { value: new Array(MATERIALS).fill(-1.0) },
        uSizeOf: { value: Array.from({ length: MATERIALS }, function () { return new THREE.Vector2(1.0, 1.0); }) },
        uReliefOf: { value: new Array(MATERIALS).fill(0.0) },
        // The mortar in its joints: its colour, and how much of it shows; 0->the material has no joints
        uJointOf: { value: Array.from({ length: MATERIALS }, function () { return new THREE.Vector4(0.0, 0.0, 0.0, 0.0); }) } };
    function finish(material, tiles, cards, patterned) {
        material.onBeforeCompile = function (shader) {
            if (patterned) {
                Object.assign(shader.uniforms, pattern);
                shader.vertexShader = shader.vertexShader
                    .replace("#include <common>", "#include <common>\nattribute float kind; varying float vKind; varying vec3 vWorld; varying vec3 vFacing;")
                    .replace("#include <project_vertex>", "#include <project_vertex>\nvKind = kind; vWorld = position; vFacing = normal;");
                shader.fragmentShader = shader.fragmentShader
                    .replace("#include <common>", "#include <common>\n" +
                        "uniform sampler2DArray uMaterials; uniform float uPatterns; uniform float uLayerOf[" + MATERIALS + "];" +
                        "uniform vec2 uSizeOf[" + MATERIALS + "]; uniform float uReliefOf[" + MATERIALS + "]; uniform vec4 uJointOf[" + MATERIALS + "];" +
                        "varying float vKind; varying vec3 vWorld; varying vec3 vFacing;")
                    // Where a spot lies in the pattern of its material: across is level along the face, up is up
                    // the wall or up the roof. Bark goes round a trunk, so it is laid on from one side
                    .replace("#include <color_fragment>", "#include <color_fragment>\n" +
                        "int made = int(vKind + 0.5);" +
                        "float layer = uPatterns > 0.0 ? uLayerOf[made] : -1.0;" +
                        "vec2 patternAt = vec2(0.0);" +
                        "if (layer >= 0.0) {" +
                        "    vec3 facing = normalize(vFacing);" +
                        "    vec3 level = abs(facing.y) > 0.999 ? vec3(1.0, 0.0, 0.0) : normalize(cross(vec3(0.0, 1.0, 0.0), facing));" +
                        "    vec3 rise = cross(facing, level);" +
                        "    patternAt = (made == " + BARK + " ? vec2(0.8 * vWorld.x + 0.6 * vWorld.z, vWorld.y)" +
                        "        : made >= " + ROAD_FROM + " ? vWorld.xz" +     // a road lies flat: laid on from above
                        "        : vec2(dot(vWorld, level), dot(vWorld, rise))) / uSizeOf[made];" +
                        "    vec4 drawn = texture(uMaterials, vec3(patternAt, layer));" +
                        "    diffuseColor.rgb *= pow(drawn.r * (255.0 / 128.0), 2.2);" +
                        "    diffuseColor.rgb = mix(diffuseColor.rgb, uJointOf[made].rgb, drawn.g * uJointOf[made].a);" +
                        "}")
                    // A pattern says how high it stands: the face turns a little towards where it rises
                    .replace("#include <normal_fragment_maps>", "#include <normal_fragment_maps>\n" +
                        "if (layer >= 0.0 && uReliefOf[made] > 0.0) {" +
                        "    float here = texture(uMaterials, vec3(patternAt, layer)).b;" +
                        "    vec2 deeper = (vec2(texture(uMaterials, vec3(patternAt + dFdx(patternAt), layer)).b," +
                        "        texture(uMaterials, vec3(patternAt + dFdy(patternAt), layer)).b) - here) * uReliefOf[made];" +
                        "    vec3 alongX = dFdx(-vViewPosition); vec3 alongY = dFdy(-vViewPosition);" +
                        "    vec3 r1 = cross(alongY, normal); vec3 r2 = cross(normal, alongX);" +
                        "    float det = dot(alongX, r1);" +
                        "    normal = normalize(abs(det) * normal - sign(det) * (deeper.x * r1 + deeper.y * r2));" +
                        "}");
            }
            if (cards) {
                shader.fragmentShader = shader.fragmentShader
                    // Far away a needle is thinner than a pixel: less solid counts as solid there
                    .replace("#include <alphatest_fragment>",
                        "if (diffuseColor.a < mix(" + SPRAYS.solid[0].toFixed(3) + ", " + SPRAYS.solid[1].toFixed(3) + ", smoothstep(" +
                        SPRAYS.over[0].toFixed(1) + ", " + SPRAYS.over[1].toFixed(1) + ", length(vViewPosition)))) discard;")
                    // A card is lit as the crown it is part of, the same from both its sides
                    .replace("#include <normal_fragment_begin>", "#include <normal_fragment_begin>\nnormal = normalize(vNormal);");
            }
            Object.assign(shader.uniforms, grade, tiles ? tile : {}, tiles ? cover : {});
            shader.vertexShader = shader.vertexShader
                .replace("#include <common>", "#include <common>\n" + (tiles ?
                    "uniform vec2 uTileOrigin; uniform vec4 uTileArea; uniform float uTileSize; uniform float uTileContrast;" +
                    "uniform vec2 uTileFade; varying vec2 vTile; varying float vTileContrast;" +
                    "varying vec2 vPlace; varying float vAway;" : ""))
                .replace("#include <color_vertex>", "#include <color_vertex>\n" +
                    "vColor.rgb = mix(vColor.rgb / 12.92, pow((vColor.rgb + 0.055) / 1.055, vec3(2.4)), step(0.04045, vColor.rgb));")
                .replace("#include <project_vertex>", "#include <project_vertex>\n" + (tiles ?
                    "vec2 place = vec2(position.x, -position.z);" +
                    "float inside = step(uTileArea.x, place.x) * step(place.x, uTileArea.z)" +
                    "    * step(uTileArea.y, place.y) * step(place.y, uTileArea.w);" +
                    "vTile = (place - uTileOrigin) / uTileSize;" +
                    "vPlace = place;" +
                    "vAway = length(mvPosition.xyz);" +
                    "vTileContrast = uTileContrast * inside * (1.0 - smoothstep(uTileFade.x, uTileFade.y, length(mvPosition.xyz)));" : ""));
            shader.fragmentShader = shader.fragmentShader
                .replace("#include <common>", "#include <common>\nuniform float uGrey; uniform vec3 uTint;" + (tiles ?
                    "varying vec2 vTile; varying float vTileContrast;" +
                    "varying vec2 vPlace; uniform vec4 uCoverArea[3]; uniform sampler2D uRelief; uniform float uReliefOn;" +
                    "uniform sampler2D uPhoto0; uniform sampler2D uPhoto1; uniform sampler2D uPhoto2;" +
                    "uniform vec3 uPhotoOn; uniform vec3 uPhotoGain; varying float vAway;" +
                    "uniform sampler2D uDetail; uniform float uDetailOn; uniform vec2 uDetailSizes; uniform vec2 uDetailFade;" +
                    "uniform sampler2D uSand; uniform sampler2D uGrassy; uniform vec2 uTextureOn; uniform vec2 uSandFrom;" +
                    "uniform vec2 uTextureSize; uniform float uTextureAgain;" +
                    // A texture twice: as large as it was photographed, and turned and larger
                    "vec3 closeBy(sampler2D picture, float size, vec2 turned) {" +
                    "    return 2.0 * texture2D(picture, vPlace / size).rgb * (0.5 + texture2D(picture, turned / (uTextureAgain * size)).rgb);" +
                    "}" +
                    // Where a spot lies in a picture over the ground: 0 to 1 from west to east and south to north
                    "vec2 coverAt(vec4 area) { return (vPlace - area.xy) / (area.zw - area.xy); }" +
                    // 1 within a picture, easing to 0 over the last hundredth at its edges
                    "float covered(vec2 at) {" +
                    "    vec2 e = smoothstep(vec2(0.0), vec2(0.01), at) * (1.0 - smoothstep(vec2(0.99), vec2(1.0), at));" +
                    "    return e.x * e.y;" +
                    "}" +
                    // The share of odd tile within the pixel, so that far away the tiles blend into their mean
                    "float oddTile(vec2 p) {" +
                    "    vec2 w = fwidth(p) + 0.001;" +
                    "    vec2 i = 2.0 * (abs(fract((p - 0.5 * w) * 0.5) - 0.5) - abs(fract((p + 0.5 * w) * 0.5) - 0.5)) / w;" +
                    "    return 0.5 - 0.5 * i.x * i.y;" +
                    "}" : ""))
                .replace("#include <color_fragment>", "#include <color_fragment>\n" + (tiles ?
                    // The photographs, the coarsest first, so that the finest lies on top
                    "vec3 drawn = diffuseColor.rgb;" +      // the colour of the mesh, before any photograph
                    "float photographed = 0.0;" +           // 1 where the photograph of the park lies
                    "if (uPhotoOn.z > 0.0) { vec2 at = coverAt(uCoverArea[2]);" +
                    "    diffuseColor.rgb = mix(diffuseColor.rgb, uPhotoGain * texture2D(uPhoto2, at).rgb, uPhotoOn.z * covered(at)); }" +
                    "if (uPhotoOn.y > 0.0) { vec2 at = coverAt(uCoverArea[1]);" +
                    "    diffuseColor.rgb = mix(diffuseColor.rgb, uPhotoGain * texture2D(uPhoto1, at).rgb, uPhotoOn.y * covered(at)); }" +
                    "float light = 0.0;" +      // of the photograph of the park here, 0 where it does not lie
                    "if (uPhotoOn.x > 0.0) { vec2 at = coverAt(uCoverArea[0]);" +
                    "    vec3 photo = texture2D(uPhoto0, at).rgb;" +
                    "    photographed = uPhotoOn.x * covered(at);" +
                    "    light = dot(photo, vec3(0.2126, 0.7152, 0.0722)) * covered(at);" +
                    "    diffuseColor.rgb = mix(diffuseColor.rgb, uPhotoGain * photo, photographed); }" +
                    // Close by: a photograph of sand or of grass, whichever the ground is there, and where there
                    // is none of its kind, grain at two sizes, the second turned so that the two never line up
                    "{" +
                    "    vec2 turned = vec2(0.80 * vPlace.x - 0.60 * vPlace.y, 0.60 * vPlace.x + 0.80 * vPlace.y);" +
                    "    float grain = 0.6 * texture2D(uDetail, vPlace / uDetailSizes.x).r + 0.4 * texture2D(uDetail, turned / uDetailSizes.y).r - 0.5;" +
                    "    vec3 plain = vec3(1.0 + 2.0 * uDetailOn * grain);" +
                    // Sand or grass: by how light the photograph is, and where it does not lie by the colour of
                    // the mesh, whose sand is lighter than its marram
                    "    float sandy = smoothstep(0.42, 0.52, dot(drawn, vec3(0.2126, 0.7152, 0.0722)));" +
                    "    float grown = mix(1.0 - sandy, 1.0 - smoothstep(uSandFrom.x, uSandFrom.y, light), photographed);" +
                    "    vec3 sand = mix(plain, closeBy(uSand, uTextureSize.x, turned), uTextureOn.x);" +
                    "    vec3 grassy = mix(plain, closeBy(uGrassy, uTextureSize.y, turned), uTextureOn.y);" +
                    "    diffuseColor.rgb *= mix(vec3(1.0), mix(sand, grassy, grown), 1.0 - smoothstep(uDetailFade.x, uDetailFade.y, vAway));" +
                    "}" +
                    "if (vTileContrast > 0.0) { diffuseColor.rgb *= pow(1.0 - vTileContrast * (2.0 * oddTile(vTile) - 1.0), 2.2); }" : ""))
                // The way the ground faces comes from the relief, where there is one: finer than the grid
                .replace("#include <normal_fragment_maps>", "#include <normal_fragment_maps>\n" + (tiles ?
                    "if (uReliefOn > 0.0) {" +
                    "    vec2 at = coverAt(uCoverArea[0]);" +
                    "    vec3 facing = texture2D(uRelief, at).xyz * 2.0 - 1.0;" +
                    "    normal = normalize(mix(normal, normalize((viewMatrix * vec4(facing, 0.0)).xyz), uReliefOn * covered(at)));" +
                    "}" : ""))
                .replace("#include <fog_fragment>",
                    "gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(dot(gl_FragColor.rgb, vec3(0.299, 0.587, 0.114))), uGrey) * uTint;\n" +
                    "#ifdef USE_FOG\n" +
                    "    gl_FragColor.rgb = mix(gl_FragColor.rgb, fogColor, 1.0 - exp(-fogDensity * vFogDepth));\n" +
                    "#endif");
        };
        material.customProgramCacheKey = function () { return tiles ? "slufter land" : (cards ? "slufter cards" : (patterned ? "slufter patterned" : "slufter")); };
        return material;
    }
    const sprayPicture = new THREE.TextureLoader().load(SPRAYS.file);
    sprayPicture.colorSpace = THREE.SRGBColorSpace;
    sprayPicture.anisotropy = 4;
    const materials = {
        ground: finish(new THREE.MeshLambertMaterial({ vertexColors: true }), true),
        // Houses, tents and towers have thin walls and roofs: both sides show
        objects: finish(new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }), false, false, true),
        trees: finish(new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }), false, false, true),
        // Window panes are dark, as the room behind them, and mirror a little of what is around them: land
        // seen straight on, sky seen from the side or from below
        glass: finish(new THREE.MeshPhysicalMaterial({ vertexColors: true, side: THREE.DoubleSide, metalness: 0.0,
            roughness: PATTERNS.glass.roughness, ior: PATTERNS.glass.ior, envMapIntensity: PATTERNS.glass.mirror }), false),
        sprays: finish(new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide, map: sprayPicture,
            alphaTest: SPRAYS.solid[0], shadowSide: THREE.DoubleSide }), false, true),
        // Roads and water lie flat on the land: nudged towards the eye, so that they never flicker against it
        roads: finish(new THREE.MeshLambertMaterial({ vertexColors: true, polygonOffset: true, polygonOffsetFactor: -2.0,
            polygonOffsetUnits: -4.0 }), false, false, true),
        water: finish(new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.12, metalness: 0.0,
            polygonOffset: true, polygonOffsetFactor: -2.0, polygonOffsetUnits: -4.0 }), false),
        // Still water mirrors the sky; the sea has waves, which the mesh has not, so it mirrors less
        sea: finish(new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.30, metalness: 0.0,
            envMapIntensity: 0.45 }), false)
    };

    // The grass. Every tuft is the same handful of blades, drawn once for every place of a square around the
    // visitor; the graphics card works out where each place lies, how high the ground is there, whether grass
    // grows there and which colour the photograph has there, so the page does no work when the visitor moves.
    // A place belongs to the ground, not to the visitor: a tuft stays where it is when he walks on.
    // sunLight, skyLight: what a tuft gets from the sun, where no shadow falls, and from the sky; 0 and 1 under
    // the photograph, which has its own light
    const grass = { mesh: null, reach: 0.5 * GRASS.side * GRASS.spacing, forward: new THREE.Vector2(),
        sunLight: { value: new THREE.Vector3(0.0, 0.0, 0.0) }, skyLight: { value: new THREE.Vector3(1.0, 1.0, 1.0) } };
    function makeGrass(world, tiles) {
        // One tuft: blades in a ring, each a strip that narrows to a point. position: x across the blade from
        // -0.5 to 0.5, y along it from 0 at the foot to 1 at the tip. blade: the way it points [rad], how far
        // it leans over, its share of the tuft's height and how far from the middle it stands [m]
        const along = [0.0, 0.35, 0.7];
        const positions = [];
        const blades = [];
        const indices = [];
        for (let b = 0; b < GRASS.blades; ++b) {
            const seed = function (k) { return (Math.sin(12.9898 * (b + 1) + 78.233 * k) * 43758.5453) % 1.0; };
            const blade = [2.0 * Math.PI * (b + 0.6 * seed(1)) / GRASS.blades, 0.25 + 0.6 * Math.abs(seed(2)),
                0.6 + 0.4 * Math.abs(seed(3)), 0.015 + 0.05 * Math.abs(seed(4))];
            const first = positions.length / 3;
            along.forEach(function (t) {
                positions.push(-0.5, t, 0.0, 0.5, t, 0.0);
                blades.push.apply(blades, blade.concat(blade));
            });
            positions.push(0.0, 1.0, 0.0);
            blades.push.apply(blades, blade);
            indices.push(first, first + 1, first + 3, first, first + 3, first + 2, first + 2, first + 3, first + 5,
                first + 2, first + 5, first + 4, first + 4, first + 5, first + 6);
        }
        const geometry = new THREE.InstancedBufferGeometry();
        geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
        geometry.setAttribute("blade", new THREE.Float32BufferAttribute(blades, 4));
        geometry.setIndex(indices);
        geometry.instanceCount = GRASS.side * GRASS.side;
        // The heights of the nodes of the finest grid, as a picture the graphics card can read
        const columns = world.slufter_node_columns();
        const rows = world.slufter_node_rows();
        const heights = new THREE.DataTexture(new Float32Array(world.memory.buffer, world.slufter_node_heights(),
            columns * rows).slice(), columns, rows, THREE.RedFormat, THREE.FloatType);
        heights.needsUpdate = true;
        // The colours of the ground of the mesh at those nodes, as a picture: the grass takes its colour from it
        const colors = new Float32Array(world.memory.buffer, world.slufter_node_colors(), 3 * columns * rows);
        const pixels = new Uint8Array(4 * columns * rows);
        for (let k = 0; k < columns * rows; ++k) {
            for (let c = 0; c < 3; ++c) {
                pixels[4 * k + c] = Math.round(255.0 * Math.min(1.0, Math.max(0.0, colors[3 * k + c])));
            }
            pixels[4 * k + 3] = 255;
        }
        const drawn = new THREE.DataTexture(pixels, columns, rows, THREE.RGBAFormat, THREE.UnsignedByteType);
        drawn.colorSpace = THREE.SRGBColorSpace;
        drawn.magFilter = THREE.LinearFilter;
        drawn.minFilter = THREE.LinearFilter;
        drawn.needsUpdate = true;
        const material = new THREE.ShaderMaterial({
            uniforms: Object.assign({
                uHeights: { value: heights }, uGrid: { value: new THREE.Vector3(tiles[0], tiles[1], tiles[4]) },
                uNodes: { value: new THREE.Vector2(columns, rows) },
                uCentre: { value: new THREE.Vector2() }, uSpacing: { value: GRASS.spacing }, uSide: { value: GRASS.side },
                uReach: { value: grass.reach }, uFadeFrom: { value: GRASS.fade }, uTall: { value: new THREE.Vector2(GRASS.height[0], GRASS.height[1]) },
                uWidth: { value: GRASS.width }, uTime: { value: 0.0 }, uEye: { value: new THREE.Vector3() },
                uLow: { value: 1.0 },      // 1 on the ground, less higher up: from the air the grass is too small to see
                uGrass: { value: null }, uPhoto: cover.uPhoto0, uArea: { value: cover.uCoverArea.value[0] },
                uDrawn: { value: drawn },          // the colours of the ground of the mesh
                uBefore: { value: 0.0 },           // 1->the park before 1993, 0->as it has been since
                uPhotographed: { value: 0.0 },     // 1->the tufts take the colour of the photograph, 0->that of the mesh
                uCover: { value: GRASS.cover },
                uSunLight: grass.sunLight, uSkyLight: grass.skyLight,
                uLight: { value: 1.0 / EXPOSURE }
            }, grade, THREE.UniformsUtils.clone(THREE.UniformsLib.fog), THREE.UniformsUtils.clone(THREE.UniformsLib.lights)),
            vertexShader:
                "#include <common>\n" +
                "#include <shadowmap_pars_vertex>\n" +
                "uniform sampler2D uHeights; uniform vec3 uGrid; uniform vec2 uNodes; uniform vec2 uCentre;" +
                "uniform float uSpacing; uniform float uSide; uniform float uReach; uniform float uFadeFrom; uniform vec2 uTall; uniform float uWidth;" +
                "uniform float uTime; uniform vec3 uEye; uniform float uLow; uniform sampler2D uDrawn; uniform float uPhotographed; uniform float uBefore; uniform float uCover; uniform sampler2D uGrass; uniform sampler2D uPhoto; uniform vec4 uArea;" +
                "attribute vec4 blade;" +
                "varying vec3 vColor; varying float vFogDepth;" +
                // A number from 0 to 1 for a place, the same every time
                "float chance(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }" +
                // The ground as the mesh draws it: a tile of the grid is two triangles, split from south-west to north-east
                "float groundAt(vec2 place) {" +
                "    vec2 g = (place - uGrid.xy) / uGrid.z;" +
                "    vec2 corner = clamp(floor(g), vec2(0.0), uNodes - 2.0);" +
                "    vec2 f = clamp(g - corner, 0.0, 1.0);" +
                "    ivec2 n = ivec2(corner);" +
                "    float sw = texelFetch(uHeights, n, 0).r;" +
                "    float se = texelFetch(uHeights, n + ivec2(1, 0), 0).r;" +
                "    float nw = texelFetch(uHeights, n + ivec2(0, 1), 0).r;" +
                "    float ne = texelFetch(uHeights, n + ivec2(1, 1), 0).r;" +
                "    return f.x >= f.y ? sw + (se - sw) * f.x + (ne - se) * f.y : sw + (ne - nw) * f.x + (nw - sw) * f.y;" +
                "}" +
                "void main() {" +
                "    float id = float(gl_InstanceID);" +
                "    vec2 cell = vec2(mod(id, uSide), floor(id / uSide)) - 0.5 * uSide + floor(uCentre / uSpacing);" +
                "    float r1 = chance(cell); float r2 = chance(cell + 17.3); float r3 = chance(cell + 51.7); float r4 = chance(cell + 91.1);" +
                "    vec2 place = (cell + vec2(r1, r2)) * uSpacing;" +     // east and north [m]
                "    vec2 at = (place - uArea.xy) / (uArea.zw - uArea.xy);" +
                "    vec4 grows = textureLod(uGrass, at, 0.0);" +     // red: today, green: before 1993
                "    float thick = at == clamp(at, 0.0, 1.0) ? mix(grows.r, grows.g, uBefore) : 0.0;" +
                "    float fade = (1.0 - smoothstep(uFadeFrom * uReach, uReach, distance(place, uCentre))) * uLow;" +
                // A place has a tuft by chance, the same every time: the thinner the grass, the fewer
                "    if (fade <= 0.0 || thick < 0.08 + 0.84 * r3 || chance(cell + 33.7) >= uCover) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }" +
                "    float t = position.y;" +
                "    float tall = mix(uTall.x, uTall.y, r4) * (0.6 + 0.4 * thick) * blade.z * (0.35 + 0.65 * fade);" +
                "    float turn = blade.x + 6.2832 * r3;" +
                "    vec2 out_ = vec2(cos(turn), sin(turn));" +
                "    float ground = groundAt(place);" +
                "    float away = distance(vec3(place.x, ground, -place.y), uEye);" +
                // The wind: every tuft sways, and gusts pass over the dune
                "    float sway = 0.05 * sin(1.9 * uTime + 0.35 * place.x + 0.27 * place.y + blade.x) + 0.05 * sin(0.7 * uTime + 0.06 * place.x - 0.04 * place.y);" +
                "    vec2 flat_ = out_ * (blade.w + blade.y * t * t * tall) + vec2(0.8, 0.6) * sway * t * t * tall * 2.0" +
                "        + vec2(-out_.y, out_.x) * position.x * uWidth * (1.0 + 0.05 * away) * (1.0 - 0.8 * t);" +
                "    float up = tall * t * (1.0 - 0.3 * blade.y * t) - 0.03;" +
                "    vec4 worldPosition = vec4(place.x + flat_.x, ground + up, -(place.y + flat_.y), 1.0);" +
                "    vec4 mvPosition = viewMatrix * worldPosition;" +
                // The colour of the ground where the tuft stands, of the photograph or of the mesh: darker at
                // its foot, lighter and more like straw at its tip
                "    vec3 own = textureLod(uDrawn, ((place - uGrid.xy) / uGrid.z + 0.5) / uNodes, 0.0).rgb;" +
                "    vec3 photo = mix(own, textureLod(uPhoto, at, 1.0).rgb, uPhotographed);" +
                "    vec3 straw = vec3(0.62, 0.55, 0.30) * dot(photo, vec3(0.3333)) * 1.9;" +
                "    vColor = mix(photo, straw, 0.3) * mix(0.5, 1.15, t) * (0.85 + 0.3 * chance(cell + blade.x));" +
                "    vFogDepth = -mvPosition.z;" +
                "    gl_Position = projectionMatrix * mvPosition;" +
                // Where the drawn shadows fall: a tuft takes them as level ground does
                "    vec3 transformedNormal = normalMatrix * vec3(0.0, 1.0, 0.0);\n" +
                "    #include <shadowmap_vertex>\n" +
                "}",
            fragmentShader:
                "#include <common>\n" +
                "#include <packing>\n" +
                "#include <bsdfs>\n" +
                "#include <lights_pars_begin>\n" +
                "#include <shadowmap_pars_fragment>\n" +
                "#include <shadowmask_pars_fragment>\n" +
                "uniform float uLight; uniform vec3 uSunLight; uniform vec3 uSkyLight;" +
                "uniform float uGrey; uniform vec3 uTint; uniform vec3 fogColor; uniform float fogDensity;" +
                "varying vec3 vColor; varying float vFogDepth;" +
                "void main() {" +
                "    gl_FragColor = vec4(vColor * (uSkyLight + uSunLight * getShadowMask()) * uLight, 1.0);\n" +
                "    #include <tonemapping_fragment>\n" +
                "    #include <colorspace_fragment>\n" +
                "    gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(dot(gl_FragColor.rgb, vec3(0.299, 0.587, 0.114))), uGrey) * uTint;" +
                "    gl_FragColor.rgb = mix(gl_FragColor.rgb, fogColor, 1.0 - exp(-fogDensity * vFogDepth));" +
                "}",
            side: THREE.DoubleSide, fog: true, lights: true
        });
        grass.mesh = new THREE.Mesh(geometry, material);
        grass.mesh.receiveShadow = true;
        grass.mesh.frustumCulled = false;
        grass.mesh.matrixAutoUpdate = false;
        grass.mesh.visible = false;
        scene.add(grass.mesh);
    }

    // A part of the world's mesh as three.js takes it. The mesh is cut into squares of cell metres (0->one piece),
    // by the first corner of every triangle, so that only what is in view is drawn. The corners of a triangle
    // are put in the order that makes it face the way its normals say. A piece is 21 bytes a vertex, and is let
    // go here as soon as the graphics card has it.
    // made: true->every corner also gets the material of its triangle, and the glass comes apart from the rest
    function pieces(world, from, count, cell, made) {
        const runs = new Uint32Array(world.memory.buffer, world.slufter_material_runs(), 2 * world.slufter_material_run_count());
        let run = 0;        // the run the triangle at hand lies in: the triangles come in the order of the runs
        const kinds = made ? new Uint8Array(count / 3) : null;
        const floats = new Float32Array(world.memory.buffer, world.slufter_vertices() + VERTEX_BYTES * from, 7 * count);
        const shorts = new Uint16Array(world.memory.buffer, world.slufter_vertices() + VERTEX_BYTES * from, 14 * count);
        const triangles = count / 3;
        const keys = new Int32Array(triangles);
        const sizes = new Map();
        for (let t = 0; t < triangles; ++t) {
            let key = cell > 0.0
                ? (Math.floor(floats[21 * t] / cell) + 1024) * 2048 + Math.floor(floats[21 * t + 2] / cell) + 1024 : 0;
            if (made) {
                while (run + 1 < runs.length / 2 && runs[2 * (run + 1)] <= from + 3 * t) {
                    ++run;
                }
                kinds[t] = runs[2 * run + 1];
                key = 2 * key + (kinds[t] === GLASS ? 1 : 0);
            }
            keys[t] = key;
            sizes.set(key, (sizes.get(key) || 0) + 1);
        }
        const cut = new Map();
        sizes.forEach(function (size, key) {
            cut.set(key, { position: new Float32Array(9 * size), color: new Uint8Array(9 * size),
                normal: new Int16Array(9 * size), kind: made ? new Uint8Array(3 * size) : null,
                glass: made && key % 2 === 1, at: 0 });
        });
        const n = new Float64Array(9);
        for (let t = 0; t < triangles; ++t) {
            const piece = cut.get(keys[t]);
            if (made) {
                piece.kind.fill(kinds[t], piece.at, piece.at + 3);
            }
            // The normals, unfolded as Mesh::normalOf does
            for (let c = 0; c < 3; ++c) {
                const u = shorts[14 * (3 * t + c) + 12] / 65535.0 * 2.0 - 1.0;
                const v = shorts[14 * (3 * t + c) + 13] / 65535.0 * 2.0 - 1.0;
                const y = 1.0 - Math.abs(u) - Math.abs(v);
                const fold = Math.max(-y, 0.0);
                const x = u + (u >= 0.0 ? -fold : fold);
                const z = v + (v >= 0.0 ? -fold : fold);
                const length = Math.hypot(x, y, z);
                n[3 * c] = x / length;
                n[3 * c + 1] = y / length;
                n[3 * c + 2] = z / length;
            }
            const a = 21 * t;
            const ux = floats[a + 7] - floats[a], uy = floats[a + 8] - floats[a + 1], uz = floats[a + 9] - floats[a + 2];
            const vx = floats[a + 14] - floats[a], vy = floats[a + 15] - floats[a + 1], vz = floats[a + 16] - floats[a + 2];
            const faces = (uy * vz - uz * vy) * (n[0] + n[3] + n[6]) + (uz * vx - ux * vz) * (n[1] + n[4] + n[7])
                + (ux * vy - uy * vx) * (n[2] + n[5] + n[8]);
            for (let c = 0; c < 3; ++c) {
                const corner = faces >= 0.0 || c === 0 ? c : 3 - c;
                const source = a + 7 * corner;
                const target = 3 * piece.at++;
                for (let k = 0; k < 3; ++k) {
                    piece.position[target + k] = floats[source + k];
                    piece.color[target + k] = Math.round(255.0 * Math.min(1.0, Math.max(0.0, floats[source + 3 + k])));
                    piece.normal[target + k] = Math.round(32767.0 * n[3 * corner + k]);
                }
            }
        }
        return Array.from(cut.values());
    }
    function release() {
        this.array = null;
    }
    function part(world, from, count, cell, material, casts, made) {
        const group = new THREE.Group();
        group.matrixAutoUpdate = false;
        if (count === 0) {
            return group;
        }
        pieces(world, from, count, cell, made).forEach(function (piece) {
            const geometry = new THREE.BufferGeometry();
            geometry.setAttribute("position", new THREE.BufferAttribute(piece.position, 3).onUpload(release));
            geometry.setAttribute("color", new THREE.BufferAttribute(piece.color, 3, true).onUpload(release));
            geometry.setAttribute("normal", new THREE.BufferAttribute(piece.normal, 3, true).onUpload(release));
            if (made) {
                geometry.setAttribute("kind", new THREE.BufferAttribute(piece.kind, 1).onUpload(release));
            }
            geometry.computeBoundingSphere();
            geometry.computeBoundingBox();
            const mesh = new THREE.Mesh(geometry, piece.glass ? materials.glass : material);
            mesh.matrixAutoUpdate = false;
            mesh.castShadow = casts;
            mesh.receiveShadow = true;
            group.add(mesh);
        });
        return group;
    }

    // The shadow of a crown is that of its needles, not of its cards
    const sprayShadow = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map: sprayPicture,
        alphaTest: SPRAYS.shadow, side: THREE.DoubleSide });
    // The crowns of the trees: every spray a card of two triangles, cut into cells like the mesh. The picture
    // holds two sprays of each kind side by side: a pine in needle, below it bare twigs, below those a shrub in leaf
    function sprayMeshes(world) {
        const all = world.slufter_spray_count();
        const floats = new Float32Array(world.memory.buffer, world.slufter_sprays(), SPRAY_FLOATS * all);
        const sizes = new Map();
        const keyOf = function (k) {
            return (Math.floor(floats[SPRAY_FLOATS * k] / CELL.trees) + 1024) * 2048 + Math.floor(floats[SPRAY_FLOATS * k + 2] / CELL.trees) + 1024;
        };
        for (let k = 0; k < all; k += SPRAYS.every) {
            sizes.set(keyOf(k), (sizes.get(keyOf(k)) || 0) + 1);
        }
        const made = new Map();
        sizes.forEach(function (size, key) {
            made.set(key, { position: new Float32Array(12 * size), uv: new Float32Array(8 * size), color: new Uint8Array(12 * size),
                normal: new Int8Array(12 * size), index: 4 * size > 65535 ? new Uint32Array(6 * size) : new Uint16Array(6 * size),
                at: 0 });
        });
        const CORNERS = [[-1.0, 0.0], [1.0, 0.0], [1.0, 1.0], [-1.0, 1.0]];    // across and along
        for (let k = 0; k < all; k += SPRAYS.every) {
            const piece = made.get(keyOf(k));
            const f = SPRAY_FLOATS * k;
            const column = (k / SPRAYS.every) % 2;
            const row = 2 - Math.round(floats[f + 15]);     // from the lower edge of the picture: leaf, bare, needle
            for (let c = 0; c < 4; ++c) {
                const v = 4 * piece.at + c;
                for (let a = 0; a < 3; ++a) {
                    piece.position[3 * v + a] = floats[f + a] + SPRAYS.larger * (CORNERS[c][0] * floats[f + 6 + a] + CORNERS[c][1] * floats[f + 3 + a]);
                    piece.normal[3 * v + a] = Math.round(127.0 * floats[f + 9 + a]);
                    piece.color[3 * v + a] = Math.round(255.0 * Math.min(1.0, Math.max(0.0, floats[f + 12 + a])));
                }
                piece.uv[2 * v] = 0.5 * (column + 0.5 + 0.5 * CORNERS[c][0]);
                piece.uv[2 * v + 1] = (row + CORNERS[c][1]) / 3.0;
            }
            piece.index.set([0, 1, 2, 0, 2, 3].map(function (corner) { return 4 * piece.at + corner; }), 6 * piece.at);
            piece.at++;
        }
        return Array.from(made.values()).map(function (piece) {
            const geometry = new THREE.BufferGeometry();
            geometry.setAttribute("position", new THREE.BufferAttribute(piece.position, 3).onUpload(release));
            geometry.setAttribute("uv", new THREE.BufferAttribute(piece.uv, 2).onUpload(release));
            geometry.setAttribute("color", new THREE.BufferAttribute(piece.color, 3, true).onUpload(release));
            geometry.setAttribute("normal", new THREE.BufferAttribute(piece.normal, 3, true).onUpload(release));
            geometry.setIndex(new THREE.BufferAttribute(piece.index, 1).onUpload(release));
            geometry.computeBoundingSphere();
            geometry.computeBoundingBox();
            const mesh = new THREE.Mesh(geometry, materials.sprays);
            mesh.matrixAutoUpdate = false;
            mesh.customDepthMaterial = sprayShadow;
            mesh.castShadow = true;
            mesh.receiveShadow = true;
            return mesh;
        });
    }
    function resize() {
        const ratio = Math.min(window.devicePixelRatio || 1.0, MAX_PIXEL_RATIO);
        const width = Math.max(1, Math.floor(canvas.clientWidth * ratio));
        const height = Math.max(1, Math.floor(canvas.clientHeight * ratio));
        if (canvas.width !== width || canvas.height !== height) {
            renderer.setSize(width, height, false);
        }
    }

    function readString(world, pointer) {
        const bytes = new Uint8Array(world.memory.buffer);
        let end = pointer;
        while (bytes[end] !== 0) {
            ++end;
        }
        return new TextDecoder().decode(bytes.subarray(pointer, end));
    }

    const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];

    // The pictures over the ground come in after the first picture of the world; without them the ground is
    // lit by the normals of its grid and keeps its drawn colours. The photograph is of today, so the park of
    // other years is drawn without it.
    const photos = { arrived: [false, false, false], today: true, year: null, sand: false, grassy: false };
    function showPhotos() {
        const shown = photos.today && showAerial;
        cover.uPhotoOn.value.set(shown && photos.arrived[0] ? 1.0 : 0.0, shown && photos.arrived[1] ? 1.0 : 0.0,
            shown && photos.arrived[2] ? 1.0 : 0.0);
        // The textures lie on the ground with or without the photograph, each on its own kind of ground
        cover.uTextureOn.value.set(photos.sand ? TEXTURE.strength : 0.0, photos.grassy ? TEXTURE.strength : 0.0);
    }
    function coverGround(ground) {
        const picture = function (file, isColour, arrived) {
            new THREE.TextureLoader().load("data/" + file, function (texture) {
                texture.colorSpace = isColour ? THREE.SRGBColorSpace : THREE.NoColorSpace;
                texture.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
                arrived(texture);
            });
        };
        // The textures of sand and grass from close by
        [["sand", "uSand", 0], ["grass", "uGrassy", 1]].forEach(function (kind) {
            const texture = (ground.textures || {})[kind[0]];
            if (texture) {
                picture(texture.file, false, function (arrived) {
                    arrived.wrapS = THREE.RepeatWrapping;
                    arrived.wrapT = THREE.RepeatWrapping;
                    cover[kind[1]].value = arrived;
                    photos[kind[0] === "sand" ? "sand" : "grassy"] = true;
                });
                cover.uTextureSize.value.setComponent(kind[2], texture.size_m);
                if (!photos.texturesNamed) {
                    photos.texturesNamed = true;
                    document.getElementById("credit").insertAdjacentHTML("beforeend", " &middot; Textures: Poly Haven (CC0)");
                }
            }
        });
        ground.covers.slice(0, COVERS).forEach(function (entry, index) {
            cover.uCoverArea.value[index].set(entry.area[0], entry.area[1], entry.area[2], entry.area[3]);
            if (ground.detail && index === 0) {
                picture(ground.detail.file, false, function (texture) {
                    texture.wrapS = THREE.RepeatWrapping;
                    texture.wrapT = THREE.RepeatWrapping;
                    cover.uDetail.value = texture;
                    cover.uDetailOn.value = DETAIL.strength;
                });
            }
            if (entry.grass && index === 0) {
                picture(entry.grass.file, false, function (texture) {
                    grass.picture = texture;
                });
            }
            if (entry.relief && index === 0) {
                picture(entry.relief.file, false, function (texture) {
                    cover.uRelief.value = texture;
                    cover.uReliefOn.value = 1.0;
                });
            }
            const photo = PHONE && entry.photo_small ? entry.photo_small : entry.photo;
            if (photo) {
                picture(photo.file, true, function (texture) {
                    cover["uPhoto" + index].value = texture;
                    photos.arrived[index] = true;
                    showPhotos();
                });
                // Its licence asks for its maker to be named
                if (photos.year === null) {
                    photos.year = entry.photo_year || "";
                    document.getElementById("credit").insertAdjacentHTML("beforeend", " &middot; Aerial photograph " +
                        photos.year + ": Beeldmateriaal.nl (CC BY 4.0)");
                }
            }
        });
    }

    // The patterns of the materials come in after the world: a strip of grey squares, which becomes one picture
    // with a layer for each. Without them every face keeps its plain colour
    function loadPatterns() {
        fetch(PATTERNS.index).then(function (response) {
            return response.ok ? response.json() : Promise.reject(new Error(PATTERNS.index));
        }).then(function (index) {
            const image = new Image();
            image.onload = function () {
                const size = index.tile;
                const layers = index.layers.length;
                const canvas = document.createElement("canvas");
                canvas.width = size;
                canvas.height = size * layers;
                const context = canvas.getContext("2d", { willReadFrequently: true });
                context.drawImage(image, 0, 0);
                const pixels = context.getImageData(0, 0, size, size * layers).data;
                // A layer is stored from its lower row up, the strip from its upper row down
                const drawn = new Uint8Array(4 * size * size * layers);
                for (let layer = 0; layer < layers; ++layer) {
                    for (let row = 0; row < size; ++row) {
                        const source = 4 * size * (layer * size + size - 1 - row);
                        drawn.set(pixels.subarray(source, source + 4 * size), 4 * size * (layer * size + row));
                    }
                }
                const texture = new THREE.DataArrayTexture(drawn, size, size, layers);
                texture.format = THREE.RGBAFormat;
                texture.type = THREE.UnsignedByteType;
                texture.wrapS = THREE.RepeatWrapping;
                texture.wrapT = THREE.RepeatWrapping;
                texture.magFilter = THREE.LinearFilter;
                texture.minFilter = THREE.LinearMipmapLinearFilter;
                texture.generateMipmaps = true;
                texture.anisotropy = 4;
                texture.needsUpdate = true;
                index.layers.forEach(function (layer, at) {
                    if (layer.material > 0 && layer.material < MATERIALS) {
                        pattern.uLayerOf.value[layer.material] = at;
                        pattern.uSizeOf.value[layer.material].set(layer.size_m[0], layer.size_m[1]);
                        pattern.uReliefOf.value[layer.material] = PATTERNS.relief * layer.relief;
                        if (layer.joint) {
                            // As the colours of the mesh: from the screen to light
                            pattern.uJointOf.value[layer.material].set(Math.pow(layer.joint[0], 2.2), Math.pow(layer.joint[1], 2.2),
                                Math.pow(layer.joint[2], 2.2), layer.joint_strength);
                        }
                    }
                });
                pattern.uMaterials.value = texture;
                pattern.uPatterns.value = 1.0;
            };
            image.src = "data/" + index.file;
        }).catch(function (error) {
            console.warn("no patterns of materials:", error.message);
        });
    }

    function start(world, file, ground) {
        if (world._initialize) {
            world._initialize();
        }
        // The world file goes into the program's memory, which then builds the world from it
        const address = world.slufter_alloc(file.byteLength);
        new Uint8Array(world.memory.buffer, address, file.byteLength).set(new Uint8Array(file));
        world.slufter_init();
        if (world.slufter_bytes_per_vertex() !== VERTEX_BYTES || world.slufter_bytes_per_spray() !== 4 * SPRAY_FLOATS) {
            fail("slufter.wasm and slufter.js do not belong together");
            return;
        }
        loadPatterns();
        window.slufter = world; // handy in the browser console
        window.slufterPicture = { renderer: renderer, scene: scene, camera: camera };

        // The park stands still within an era, so its mesh is handed to three.js once for each era that is
        // chosen: the land, the sea, what stands on the land, the trees, the water and the roads
        let parts = null;
        let shadowsStale = true;    // true->the shadows are drawn again in the next picture
        let seasonShown = false;    // true->the trees are in the colours of the aerial photograph
        function upload() {
            if (parts !== null) {
                Object.keys(parts).forEach(function (name) {
                    scene.remove(parts[name]);
                    parts[name].children.forEach(function (mesh) { mesh.geometry.dispose(); });
                });
            }
            const count = world.slufter_vertex_count();
            const ground = world.slufter_ground_vertex_count();
            const sea = world.slufter_sea_vertex_count();
            const trees = world.slufter_tree_vertex_count();
            const flat = world.slufter_flat_vertex_count();
            const water = world.slufter_water_vertex_count();
            const objects = count - ground - sea - trees - flat;
            parts = {
                ground: part(world, 0, ground, CELL.ground, materials.ground, false),
                sea: part(world, ground, sea, 0.0, materials.sea, false),
                objects: part(world, ground + sea, objects, CELL.objects, materials.objects, true, true),
                trees: part(world, ground + sea + objects, trees, CELL.trees, materials.trees, true, true),
                water: part(world, count - flat, water, CELL.flat, materials.water, false),
                roads: part(world, count - flat + water, flat - water, CELL.flat, materials.roads, false, true)
            };
            sprayMeshes(world).forEach(function (mesh) { parts.trees.add(mesh); });
            Object.keys(parts).forEach(function (name) { scene.add(parts[name]); });
            shadowsStale = true;
        }
        upload();
        // The era: 0->1957 to 1971, 1->1971 to 1993, 2->1993 to 2013, 3->2013 to today
        const eraChoice = choice("era", function (value) {
            world.slufter_set_era(Number(value));
            upload();
            photos.today = world.slufter_era() === TODAY;
            showPhotos();
        });
        eraChoice.set(world.slufter_era(), true);
        photos.today = world.slufter_era() === TODAY;
        // The tiles of the finest grid; a centimetre more all round, so that its edge counts as inside
        const tiles = Array.from(new Float32Array(world.memory.buffer, world.slufter_tiles(), 6));
        const tilePair = 2.0 * tiles[4];   // origins a pair of tiles apart keep odd tiles odd
        tile.uTileArea.value.set(tiles[0] - 0.01, tiles[1] - 0.01, tiles[2] + 0.01, tiles[3] + 0.01);
        tile.uTileSize.value = tiles[4];
        makeGrass(world, tiles);

        // The weather: its sky, its light and its haze
        const clearRange = world.slufter_fog_range();
        let shownWeather = null;
        function showWeather(name) {
            const w = WEATHERS[name];
            shownWeather = name;
            sky.visible = w.sun;
            dome.visible = !w.sun;
            sun.visible = w.sun;
            if (!w.sun) {
                dome.material.uniforms.uLow.value.setRGB(w.haze[0], w.haze[1], w.haze[2]);
                dome.material.uniforms.uHigh.value.setRGB(w.zenith[0], w.zenith[1], w.zenith[2]);
            }
            skyLight.color.setRGB(w.sky[0], w.sky[1], w.sky[2]);
            skyLight.groundColor.setRGB(w.ground[0], w.ground[1], w.ground[2]);
            skyLight.intensity = w.skyLight * Math.PI / EXPOSURE;
            // What level ground gets from the sun and the sky; the photograph is divided by it
            const high = w.sun ? SUN.light * Math.sin(SUN.elevation * Math.PI / 180.0) : 0.0;
            cover.uPhotoGain.value.set(PHOTO_GAIN / (high * SUN.color[0] + w.skyLight * w.sky[0]),
                PHOTO_GAIN / (high * SUN.color[1] + w.skyLight * w.sky[1]), PHOTO_GAIN / (high * SUN.color[2] + w.skyLight * w.sky[2]));
            scene.fog.color.setRGB(w.haze[0], w.haze[1], w.haze[2], THREE.SRGBColorSpace);
            scene.fog.density = 1.0 / (w.fog !== null ? w.fog : clearRange);
            renderer.setClearColor(scene.fog.color);
            grade.uGrey.value = w.grey;
            grade.uTint.value.setRGB(w.tint[0], w.tint[1], w.tint[2]);
            mirrorSky(w.sun, w.haze);
            shadowsStale = true;
        }

        // The square of the shadows: around the visitor, moved on in steps, wider the higher he flies
        const shadowRight = new THREE.Vector3().crossVectors(new THREE.Vector3(0.0, 1.0, 0.0), sunTowards).normalize();
        const shadowUp = new THREE.Vector3().crossVectors(sunTowards, shadowRight).normalize();
        const shadowCentre = new THREE.Vector3();
        let shadowKey = "";
        function placeShadows(eye, altitude) {
            const needed = Math.max(1.0, SHADOW.perAltitude * altitude / SHADOW.reach);
            const reach = SHADOW.reach * Math.pow(2.0, Math.min(SHADOW.doublings, Math.ceil(Math.log2(needed))));
            const step = reach / 8.0;
            const east = Math.round(eye[0] / step);
            const south = Math.round(eye[2] / step);
            const key = reach + " " + east + " " + south;
            if (key === shadowKey && !shadowsStale) {
                return;
            }
            shadowKey = key;
            shadowsStale = false;
            // The middle of the square, moved on to a whole pixel of the shadow map, so that shadows do not
            // creep when the square moves
            const pixel = 2.0 * reach / SHADOW.mapSize;
            shadowCentre.set(east * step, 0.0, south * step);
            const across = Math.round(shadowCentre.dot(shadowRight) / pixel) * pixel;
            const along = Math.round(shadowCentre.dot(shadowUp) / pixel) * pixel;
            const deep = shadowCentre.dot(sunTowards);
            shadowCentre.set(0.0, 0.0, 0.0).addScaledVector(shadowRight, across).addScaledVector(shadowUp, along)
                .addScaledVector(sunTowards, deep);
            const back = 2.0 * reach + 200.0;   // the sun's camera stands this far back from the middle [m]
            sun.target.position.copy(shadowCentre);
            sun.position.copy(shadowCentre).addScaledVector(sunTowards, back);
            sun.target.updateMatrixWorld();
            sun.updateMatrixWorld();
            const lens = sun.shadow.camera;
            lens.left = -reach;
            lens.right = reach;
            lens.bottom = -reach;
            lens.top = reach;
            lens.near = 1.0;
            lens.far = 2.0 * back;
            lens.updateProjectionMatrix();
            sun.shadow.bias = -0.00004 * 880.0 / lens.far;
            sun.shadow.normalBias = 1.2 * pixel;
            sun.shadow.needsUpdate = true;
        }

        const lookAt = new THREE.Vector3();
        let last = performance.now();
        function tick(now) {
            const elapsed = Math.min(0.1, (now - last) / 1000.0);
            last = now;

            if (resetRequested) {
                resetRequested = false;
                world.slufter_reset();
            }
            if (gotoRequested > 0) {
                if (!world.slufter_goto(gotoRequested)) {
                    numberInput.value = "";
                    numberInput.placeholder = "?";
                }
                gotoRequested = 0;
            }
            if (lensChanged) {
                lensChanged = false;
                world.slufter_set_field_of_view(lens);
            }
            if (paceChanged) {
                paceChanged = false;
                world.slufter_set_pace(pace);
            }
            if (lookTurn !== 0.0 || lookLift !== 0.0) {
                world.slufter_look(lookTurn, lookLift);
                lookTurn = 0.0;
                lookLift = 0.0;
            }
            if (riseNotches !== 0.0) {
                world.slufter_rise(riseNotches);
                riseNotches = 0.0;
            }
            if (landRequested) {
                landRequested = false;
                world.slufter_land();
            }
            world.slufter_set_controls((keys.ahead ? 1.0 : 0.0) - (keys.back ? 1.0 : 0.0),
                (keys.stepRight ? 1.0 : 0.0) - (keys.stepLeft ? 1.0 : 0.0),
                (keys.right ? 1.0 : 0.0) - (keys.left ? 1.0 : 0.0),
                (keys.up ? 1.0 : 0.0) - (keys.down ? 1.0 : 0.0));
            world.slufter_step(elapsed);
            const f = readString(world, world.slufter_hud()).split("|");

            resize();
            // Views are recreated every frame because the memory may have grown
            const eye = new Float32Array(world.memory.buffer, world.slufter_eye(), 3);
            const gaze = new Float32Array(world.memory.buffer, world.slufter_gaze(), 3);
            const clip = new Float32Array(world.memory.buffer, world.slufter_clip(), 2);
            camera.position.set(eye[0], eye[1], eye[2]);
            camera.lookAt(lookAt.set(eye[0] + gaze[0], eye[1] + gaze[1], eye[2] + gaze[2]));
            camera.fov = world.slufter_field_of_view();
            camera.aspect = canvas.width / canvas.height;
            camera.near = clip[0];
            camera.far = clip[1];
            camera.updateProjectionMatrix();
            camera.updateMatrixWorld();

            if (weather !== shownWeather) {
                showWeather(weather);
            }
            // The sky around the eye; its clouds drift
            sky.position.copy(camera.position);
            sky.updateMatrixWorld();
            sky.material.uniforms.time.value = now / 1000.0;
            dome.position.copy(camera.position);
            dome.updateMatrixWorld();
            // Under the photograph: no roads of the mesh and no drawn shadows on the ground
            showPhotos();
            const photographed = cover.uPhotoOn.value.x > 0.0;
            // The trees are of the time of year of the ground: as in the photograph where it lies, else in
            // their own green. Another season is another mesh, as another era is
            if (photographed !== seasonShown) {
                seasonShown = photographed;
                world.slufter_set_season(photographed ? 1 : 0);
                upload();
            }
            // The grass stands on the park, around a spot a little ahead of the visitor, and only
            // when he is near enough to the ground to see it
            if (grass.picture && grass.mesh.material.uniforms.uGrass.value === null) {
                grass.mesh.material.uniforms.uGrass.value = grass.picture;
            }
            const low = 1.0 - Math.min(1.0, Math.max(0.0, (Number(f[10]) - 0.4 * grass.reach) / (0.4 * grass.reach)));
            grass.mesh.visible = showGrass && grass.mesh.material.uniforms.uGrass.value !== null && low > 0.0;
            if (grass.mesh.visible) {
                const uniforms = grass.mesh.material.uniforms;
                grass.forward.set(gaze[0], -gaze[2]).normalize();
                const wider = photographed ? 1.0 : GRASS.plain.wider;
                uniforms.uSpacing.value = GRASS.spacing * wider;
                uniforms.uReach.value = grass.reach * wider;
                uniforms.uFadeFrom.value = photographed ? GRASS.fade : GRASS.plain.fade;
                uniforms.uCentre.value.set(eye[0] + 0.3 * grass.reach * wider * grass.forward.x,
                    -eye[2] + 0.3 * grass.reach * wider * grass.forward.y);
                uniforms.uEye.value.set(eye[0], eye[1], eye[2]);
                uniforms.uTime.value = now / 1000.0;
                uniforms.uLow.value = low;
                uniforms.uPhotographed.value = photographed ? 1.0 : 0.0;
                uniforms.uBefore.value = world.slufter_era() < BEFORE_1993 ? 1.0 : 0.0;
                // Under the photograph a tuft is as light as the photograph; else the sun and the sky of
                // the weather fall on it as on level ground
                if (photographed) {
                    grass.sunLight.value.set(0.0, 0.0, 0.0);
                    grass.skyLight.value.set(1.0, 1.0, 1.0);
                } else {
                    const w = WEATHERS[weather];
                    const high = w.sun ? SUN.light * Math.sin(SUN.elevation * Math.PI / 180.0) : 0.0;
                    grass.sunLight.value.set(high * SUN.color[0], high * SUN.color[1], high * SUN.color[2]);
                    grass.skyLight.value.set(w.skyLight * w.sky[0], w.skyLight * w.sky[1], w.skyLight * w.sky[2]);
                }
            }
            if (parts.ground.children.length > 0 && parts.ground.children[0].receiveShadow === photographed) {
                parts.ground.children.forEach(function (mesh) { mesh.receiveShadow = !photographed; });
            }
            // Under the photograph the roads are in the photograph; with Roads on they are drawn over it all the
            // same, not quite solid, and like the ground there without the shadows that the photograph has already
            if (parts.roads.visible !== (!photographed || showRoads) || materials.roads.transparent !== photographed
                || (parts.roads.children.length > 0 && parts.roads.children[0].receiveShadow === photographed)) {
                parts.roads.visible = !photographed || showRoads;
                parts.roads.children.forEach(function (mesh) { mesh.receiveShadow = !photographed; });
                materials.roads.transparent = photographed;
                materials.roads.opacity = photographed ? ROADS.over : 1.0;
                materials.roads.depthWrite = !photographed;
                materials.roads.needsUpdate = true;
            }
            if (parts.trees.visible !== showTrees) {
                parts.trees.visible = showTrees;
                shadowsStale = true;
            }
            // The tiles of the land are counted from a corner near the eye, so that the numbers stay small
            tile.uTileOrigin.value.set(tiles[0] + tilePair * Math.floor((eye[0] - tiles[0]) / tilePair),
                tiles[1] + tilePair * Math.floor((-eye[2] - tiles[1]) / tilePair));
            tile.uTileContrast.value = showTiles ? tiles[5] : 0.0;
            if (sun.visible) {
                placeShadows(eye, Number(f[10]));
            }
            renderer.render(scene, camera);
            loading.hidden = true;      // the first picture is there

            const compass = COMPASS[Math.round(Number(f[8]) / 45.0) % 8];
            const flying = Number(f[10]) > 0;
            hud.where.innerHTML = "<b>" + f[0] + " km/h</b><br>" +
                (flying ? f[10] + " m above the " : "on the ") + f[9] + " &middot; ground " + f[7] + " m NAP<br>" +
                "heading " + compass + " &middot; RD " + f[5] + ", " + f[6];
            hud.house.innerHTML = f[2] !== "0" && f[2] !== ""
                ? f[2] + ", type " + f[3] + (f[3] !== f[4] ? ", drawn as " + f[4] : "")
                : "";

            window.slufterFrames = (window.slufterFrames || 0) + 1;
            requestAnimationFrame(tick);
        }
        requestAnimationFrame(tick);
        if (ground !== null) {
            coverGround(ground);
        }
    }

    // Emscripten's standalone build asks for a few WASI calls for stdio, which the
    // world never uses, and a notice when its memory grows; all are answered with 0.
    function stubs(module) {
        const imports = {};
        WebAssembly.Module.imports(module).forEach(function (entry) {
            if (entry.kind === "function") {
                imports[entry.module] = imports[entry.module] || {};
                imports[entry.module][entry.name] = function () { return 0; };
            }
        });
        return imports;
    }

    function load(path) {
        return fetch(path).then(function (response) {
            if (!response.ok) {
                throw new Error(path + ": HTTP " + response.status);
            }
            return response.arrayBuffer();
        });
    }

    // What lies over the ground is extra: without data/ground.json the world is drawn as its mesh says
    const ground = load("data/ground.json").then(function (body) {
        return JSON.parse(new TextDecoder().decode(body));
    }).catch(function () {
        return null;
    });
    Promise.all([load("slufter.wasm"), load("data/world.bin"), ground])
        .then(function (loaded) {
            return WebAssembly.compile(loaded[0]).then(function (module) {
                return WebAssembly.instantiate(module, stubs(module));
            }).then(function (instance) {
                start(instance.exports, loaded[1], loaded[2]);
            });
        })
        .catch(function (error) {
            fail("Could not start Slufter3D: " + error.message);
        });
})();
