#version 440

// The sky behind the weather (WeatherSky.qml): a gradient for the weather and the time of day,
// sun with glow and slow rays or moon in its phase and twinkling stars, two layers of drifting
// clouds, fog, rain or snow in three layers that fall slanted with the wind, hail, and a soft
// brightening of the clouds in a thunderstorm. Corners rounded like the card it lies in.
// The clouds are soft and cost the most. They are drawn before, at a fraction of the
// resolution (shaders/sky_clouds.frag), and only looked up here (`cloudField`).
//
// Everything that moves is moved by the QML side through offsets that it keeps within one period
// (all in double precision there), so that the shader never sees a large time and nothing
// jumps where an offset wraps. Unused parts are left out by uniform branches, which cost nothing
// on the GPU. Lengths are in points, the y axis points down.

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float pixelsPerPoint;
    float corner;        // radius of the corners
    float particles;     // share of rain, snow and flashes that shows (lower while at rest)
    float flash;         // brightening of the clouds by lightning now
    float cells;         // rows and columns after which the falling flakes repeat
    vec2 area;           // size of the item
    vec4 skyTop;
    vec4 skyBottom;
    vec4 sun;            // centre x, y, radius, brightness
    vec4 sunGlow;        // rgb of the glow, a: strength of the rays
    vec4 sunRays;        // number of rays, their turn (radians), reach in radii, width of the glow in radii
    vec4 moon;           // centre x, y, radius, brightness
    vec4 moonLight;      // towards the sun: x and z on the moon, z: earthshine, w: glow
    vec4 stars;          // share of cells with a star, twinkle phase (radians), cell size, star radius
    vec4 clouds;         // cover, opacity, tile size, cover kept at the bottom
    vec4 cloudLight;     // rgb of lit cloud tops
    vec4 cloudShade;     // rgb of the thick parts
    vec4 fog;            // amount, shift x in tiles, tile size, share at the top
    vec4 rain;           // amount, tilt (sideways per point of fall), unused, unused
    vec4 rainShift;      // far, middle, near layer of rain and hail as a share of their period
    vec4 rainFar;        // spacing of the columns, length of a streak, period, opacity
    vec4 rainMiddle;
    vec4 rainNear;
    vec4 rainColor;
    vec4 snow;           // amount of snow, amount of hail, sway phase (radians), sway in cells
    vec4 snowShiftFar;   // far layer xy, middle layer zw, in cells
    vec2 snowShiftNear;  // near layer, in cells
    vec4 snowFar;        // cell size, flake radius, opacity, unused
    vec4 snowMiddle;
    vec4 snowNear;
    vec4 hailLayer;      // like a layer of rain
    vec4 scrim;          // darkening at the top and its reach, at the bottom and its reach (shares)
};

// Soft noise that tiles (assets/sky-noise.png). The texture of a picture does not repeat by
// itself, so the shader wraps the coordinates. The noise is smooth enough that the half texel at
// the wrap, which the filter does not blend across, does not show. Not named `noise`: the
// translation to GLSL renames that reserved word, and the sampler would then not be found.
layout(binding = 1) uniform sampler2D cloudNoise;
// The clouds as shaders/sky_clouds.frag drew them: far and near cover, far and near top light.
layout(binding = 2) uniform sampler2D cloudField;

const float TAU = 6.2831853;

float hash(vec2 point)
{
    vec3 p = fract(vec3(point.xyx) * 0.1031);
    p += dot(p, p.yzx + 33.33);
    return fract((p.x + p.y) * p.z);
}

// One layer of rain (or hail): a streak in some columns, sheared by the wind, brighter towards
// its head.
float rainLayer(vec2 point, vec4 layer, float shift, float amount, float seed)
{
    vec2 sheared = vec2(point.x - point.y * rain.y, point.y);
    float column = floor(sheared.x / layer.x);
    if (hash(vec2(column, seed)) > amount)
        return 0.0;
    float across = sheared.x - (column + 0.2 + 0.6 * hash(vec2(column, seed + 1.0))) * layer.x;
    float along = fract(sheared.y / layer.z - shift + hash(vec2(column, seed + 2.0))) * layer.z;
    float width = 0.55 + 0.5 / pixelsPerPoint;
    float line = 1.0 - smoothstep(0.0, width, abs(across));
    return line * step(along, layer.y) * (along / layer.y) * layer.w;
}

// One layer of falling flakes: one flake in some cells, swaying a little.
float flakeLayer(vec2 point, vec4 layer, vec2 shift, float amount, float seed)
{
    vec2 at = point / layer.x - shift;
    vec2 cell = floor(at);
    vec2 key = mod(cell, cells) + seed;
    float chance = hash(key);
    if (chance > amount)
        return 0.0;
    vec2 place = vec2(0.3 + 0.4 * hash(key + 3.1), 0.2 + 0.6 * hash(key + 7.7));
    place.x += snow.w * sin(snow.z + chance * TAU);
    float apart = length((fract(at) - place) * layer.x);
    float radius = layer.y * (0.6 + 0.8 * hash(key + 5.3));
    // Soft like a flake out of focus, the nearer the softer.
    return (1.0 - smoothstep(radius * 0.45 - 0.5 / pixelsPerPoint, radius * 1.15 + 0.5 / pixelsPerPoint, apart)) * layer.z;
}

vec3 sunAndGlow(vec2 point, vec3 colour)
{
    vec2 offset = point - sun.xy;
    float apart = length(offset) / sun.z;
    float disc = 1.0 - smoothstep(0.82, 1.0, apart);
    float glow = exp(-apart / sunRays.w);
    float rays = 0.0;
    // The rays fade out towards their reach. Beyond it the angle is not needed. (Written with
    // rising edges: GLSL leaves smoothstep with edge0 >= edge1 undefined.)
    float reach = 1.0 - smoothstep(1.2, sunRays.z, apart);
    if (sunGlow.a > 0.0 && reach > 0.0) {
        float angle = atan(offset.y, offset.x);
        float wave = 0.5 + 0.5 * cos(angle * sunRays.x + sunRays.y);
        float wave3 = wave * wave * wave;
        float fan = wave3 * wave3;
        float soft = 0.5 + 0.5 * cos(angle * (sunRays.x - 3.0) - sunRays.y * 2.0);
        rays = fan * (0.6 + 0.4 * soft) * reach * sunGlow.a;
    }
    return colour + sun.w * (sunGlow.rgb * (glow * 0.55 + rays * 0.35) + vec3(1.0, 0.96, 0.86) * disc * 0.75);
}

vec3 moonDisc(vec2 point, vec3 colour)
{
    vec2 at = (point - moon.xy) / moon.z;
    float apart = length(at);
    float glow = exp(-max(apart - 1.0, 0.0) * 2.5) * moonLight.w * (1.0 - step(apart, 1.0));
    colour += moon.w * glow * vec3(0.75, 0.8, 0.9);
    if (apart > 1.0 + 1.0 / (moon.z * pixelsPerPoint))
        return colour;
    float depth = sqrt(max(1.0 - apart * apart, 0.0));
    float lit = smoothstep(-0.06, 0.06, at.x * moonLight.x + depth * moonLight.y);
    float edge = 1.0 - smoothstep(1.0 - 1.0 / (moon.z * pixelsPerPoint), 1.0, apart);
    vec3 face = vec3(0.95, 0.95, 0.97) * (0.82 + 0.18 * depth);
    vec3 shown = mix(colour + vec3(moonLight.z), face, lit);
    return mix(colour, shown, edge * moon.w);
}

vec3 starField(vec2 point, vec3 colour, float uncovered)
{
    vec2 cell = floor(point / stars.z);
    float chance = hash(cell + 11.0);
    if (chance > stars.x)
        return colour;
    vec2 place = (cell + 0.2 + 0.6 * vec2(hash(cell + 2.3), hash(cell + 4.1))) * stars.z;
    float radius = stars.w * (0.6 + 0.8 * hash(cell + 6.7));
    float spark = 1.0 - smoothstep(radius - 0.4 / pixelsPerPoint, radius + 0.6, length(point - place));
    float pace = floor(1.0 + 3.0 * hash(cell + 8.9));
    float twinkle = 0.6 + 0.4 * sin(stars.y * pace + chance * TAU);  // whole paces: no jump at 2 pi
    float fade = 1.0 - 0.6 * point.y / area.y;
    return colour + vec3(0.92, 0.94, 1.0) * spark * twinkle * fade * uncovered;
}

void main()
{
    vec2 point = qt_TexCoord0 * area;
    float down = qt_TexCoord0.y;
    vec3 colour = mix(skyTop.rgb, skyBottom.rgb, smoothstep(0.0, 1.0, down));

    vec4 field = vec4(0.0);
    if (clouds.x > 0.0)
        field = texture(cloudField, qt_TexCoord0);
    float far = field.r;
    float near = field.g;
    float uncovered = (1.0 - far) * (1.0 - near);

    if (stars.x > 0.0)
        colour = starField(point, colour, uncovered);
    if (moon.w > 0.0)
        colour = moonDisc(point, colour);

    if (clouds.x > 0.0) {
        float topFar = field.b;
        float topNear = field.a;
        vec3 lit = cloudLight.rgb + flash;
        colour = mix(colour, mix(cloudShade.rgb, lit, 0.45 + 0.35 * topFar), far);
        colour = mix(colour, mix(cloudShade.rgb, lit, 0.3 + 0.45 * topNear), near);
    }

    // The sun shines through thin clouds and hides behind thick ones.
    if (sun.w > 0.0)
        colour = mix(colour, sunAndGlow(point, colour), 1.0 - 0.8 * max(near, far));

    if (fog.x > 0.0) {
        vec2 at = vec2(point.x / (fog.z * 2.0) + fog.y, point.y / (fog.z * 0.45));
        float bands = texture(cloudNoise, fract(at + 0.5)).r;
        float amount = fog.x * mix(fog.w, 1.0, smoothstep(0.0, 1.0, down)) * (0.55 + 0.45 * bands);
        colour = mix(colour, mix(cloudShade.rgb, cloudLight.rgb, 0.6), amount);
    }

    if (rain.x > 0.0) {
        float streaks = rainLayer(point, rainFar, rainShift.x, rain.x, 1.0) + rainLayer(point, rainMiddle, rainShift.y, rain.x, 2.0)
                + rainLayer(point, rainNear, rainShift.z, rain.x, 3.0);
        colour = mix(colour, rainColor.rgb, min(streaks, 1.0) * particles);
    }
    if (snow.x > 0.0) {
        float flakes = flakeLayer(point, snowFar, snowShiftFar.xy, snow.x, 1.0)
                + flakeLayer(point, snowMiddle, snowShiftFar.zw, snow.x, 2.0)
                + flakeLayer(point, snowNear, snowShiftNear, snow.x, 3.0);
        colour = mix(colour, vec3(1.0), min(flakes, 1.0) * particles);
    }
    if (snow.y > 0.0)
        colour = mix(colour, vec3(0.92, 0.96, 1.0), min(rainLayer(point, hailLayer, rainShift.w, snow.y, 4.0), 1.0) * particles);

    colour *= 1.0 - scrim.x * (1.0 - smoothstep(0.0, scrim.y, down)) - scrim.z * smoothstep(1.0 - scrim.w, 1.0, down);

    vec2 inCorner = abs(point - area * 0.5) - area * 0.5 + corner;
    float outside = length(max(inCorner, 0.0)) + min(max(inCorner.x, inCorner.y), 0.0) - corner;
    float coverage = clamp(0.5 - outside * pixelsPerPoint, 0.0, 1.0);
    fragColor = vec4(colour, 1.0) * (coverage * qt_Opacity);
}
