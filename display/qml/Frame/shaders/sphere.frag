#version 440

// A map on a sphere: turned so that a chosen point faces the viewer, lit from one direction, with
// a soft border between the lit and the unlit side (Sphere.qml, the moon is
// one use of it).

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float turn;           // longitude in the centre as a share of one revolution
    float diameterPixels; // size of the disc on screen, for the smoothed rim
    float nightShown;     // 1: the unlit side shows the map `night`, 0: the map of the lit side
    float smoothRows;     // 1: blend the two neighbouring rows of a map as well, 0: nearest row
    vec2 tilt;            // sine and cosine of the latitude in the centre
    vec2 mapSize;         // map of the lit side in texels
    vec2 nightSize;       // map of the unlit side in texels
    vec2 terminator;      // border between lit and unlit: offset and softness
    vec2 lit;             // lit side: gamma and gain of the map
    vec2 shade;           // lit side: brightness at the border, exponent of the curve up to 1
    vec3 light;           // unit vector towards the light: x right, y up, z towards the viewer
    vec3 unlitTint;       // unlit side: light it has of its own
    vec3 unlitShare;      // unlit side: share of its map that shows
};

layout(binding = 1) uniform sampler2D surface;
layout(binding = 2) uniform sampler2D night;

const float PI = 3.14159265358979;

// One row of an equirectangular map at a column: a blend of the two neighbouring columns, so
// that the surface glides while it turns.
vec3 colourInRow(sampler2D map, vec2 size, float column, float row)
{
    float whole = floor(column);
    float share = column - whole;
    float v = (row + 0.5) / size.y;
    vec3 left = texture(map, vec2((mod(whole, size.x) + 0.5) / size.x, v)).rgb;
    vec3 right = texture(map, vec2((mod(whole + 1.0, size.x) + 0.5) / size.x, v)).rgb;
    return mix(left, right, share);
}

// The colour of an equirectangular map at a point of the sphere (x east, y north, z towards
// longitude 0, before the turn): the nearest row, or with `smoothRows` a blend of the two
// neighbouring rows too (so that a zoomed or tilting surface shows no steps).
vec3 colourAt(sampler2D map, vec2 size, vec3 point)
{
    float down = (0.5 - asin(clamp(point.y, -1.0, 1.0)) / PI) * size.y;
    float column = atan(point.x, point.z) / (2.0 * PI) * size.x + size.x * 0.5 + turn * size.x;
    if (smoothRows < 0.5)
        return colourInRow(map, size, column, min(size.y - 1.0, floor(down)));
    float above = clamp(floor(down - 0.5), 0.0, size.y - 1.0);
    float below = min(above + 1.0, size.y - 1.0);
    float share = clamp(down - 0.5 - above, 0.0, 1.0);
    return mix(colourInRow(map, size, column, above), colourInRow(map, size, column, below), share);
}

void main()
{
    vec2 disc = vec2(qt_TexCoord0.x * 2.0 - 1.0, 1.0 - qt_TexCoord0.y * 2.0);
    float fromCenter = length(disc);
    float coverage = clamp((1.0 - fromCenter) * diameterPixels * 0.5 + 0.5, 0.0, 1.0);
    if (coverage <= 0.0) {
        fragColor = vec4(0.0);
        return;
    }
    float clamped = min(fromCenter, 0.9999);
    vec2 unit = disc * (clamped / max(fromCenter, 0.0001));
    float depth = sqrt(1.0 - clamped * clamped);
    // What the viewer sees at this place, tilted back to the axis of the map.
    vec3 point = vec3(unit.x, unit.y * tilt.y + depth * tilt.x, depth * tilt.y - unit.y * tilt.x);
    vec3 map = colourAt(surface, mapSize, point);
    vec3 dim = map;
    if (nightShown > 0.5)
        dim = colourAt(night, nightSize, point);

    float towardsLight = unit.x * light.x + unit.y * light.y + depth * light.z;
    float t = clamp((towardsLight + terminator.x) / max(terminator.y, 0.0001), 0.0, 1.0);
    float soft = t * t * (3.0 - 2.0 * t);
    vec3 day = min(pow(map, vec3(lit.x)) * lit.y, 1.0) * (soft * (shade.x + (1.0 - shade.x) * pow(max(towardsLight, 0.0), shade.y)));
    vec3 unlit = (unlitTint + unlitShare * dim) * (1.0 - soft);
    fragColor = vec4(day + unlit, 1.0) * (coverage * qt_Opacity);
}
