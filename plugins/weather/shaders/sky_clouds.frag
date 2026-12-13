#version 440

// The clouds of the sky behind the weather (WeatherSky.qml), drawn at a fraction of the
// resolution: they are soft (the noise has one texel per 2.5 points), so the picture is
// sampled smoothly from here by shaders/sky.frag, which draws everything else at full
// resolution. Writes for each place how much of the far and the near layer covers the sky and
// how much lighter their tops are, all as shares from 0 to 1.

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float farScale;      // size of the far clouds against the near ones
    vec2 area;           // size of the item in points
    vec4 clouds;         // cover, opacity, tile size, cover kept at the bottom
    vec4 cloudShift;     // far layer xy, near layer zw, in tiles
};

// Soft noise that tiles (assets/sky-noise.png). See shaders/sky.frag for why it is not called
// `noise` and how it wraps.
layout(binding = 1) uniform sampler2D cloudNoise;

// One layer of clouds: how much of the sky it covers here (x), and how much lighter it is than a
// little below (y): the tops catch the light. The noise at the point itself serves both.
vec2 cloudLayer(vec2 point, vec2 shift, float scale, float cover)
{
    vec2 at = point / (clouds.z * scale) + shift;
    float here = texture(cloudNoise, fract(at)).r;
    float body = here * 0.72 + texture(cloudNoise, fract(at * 2.13 + 0.37)).r * 0.28;
    float top = here - texture(cloudNoise, fract(at - vec2(0.0, 0.035))).r;
    return vec2(smoothstep(1.0 - cover, 1.0 - cover + 0.42, body), top);
}

void main()
{
    vec2 point = qt_TexCoord0 * area;
    float cover = clouds.x * mix(1.0, clouds.w, qt_TexCoord0.y);
    vec2 far = cloudLayer(point, cloudShift.xy, farScale, cover * 0.85);
    vec2 near = cloudLayer(point, cloudShift.zw, 1.0, cover);
    fragColor = vec4(far.x * clouds.y * 0.75, near.x * clouds.y,
                     clamp(0.5 + 2.5 * far.y, 0.0, 1.0), clamp(0.5 + 2.5 * near.y, 0.0, 1.0));
}
