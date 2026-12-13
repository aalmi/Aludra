#version 440

// One pass of the soft shadow under text on a picture: blurs the coverage of `source` along
// `tapStep` with a Gaussian of 17 taps. The second pass (`toned`) turns the blurred coverage into the
// shadow: as strong as the design says where the picture behind the text is dark, and deepened
// where it is bright, so that white text stays readable there.

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float toned;         // 0: first pass, coverage only. 1: second pass, the shadow itself
    vec2 tapStep;          // distance between two taps in texture coordinates
    vec4 tint;           // colour of the shadow, its alpha is the strength on a dark picture
    float brightGain;    // on a bright picture the coverage is multiplied by this ...
    float brightCap;     // ... and the shadow is at most this strong
    float brightFrom;    // luminance of the picture from which the shadow deepens ...
    float brightUntil;   // ... and from which it is deepened fully
    float deepen;        // 0: there is no picture to look at, the shadow is that of the design
};

layout(binding = 1) uniform sampler2D source;
layout(binding = 2) uniform sampler2D ground;

void main()
{
    float coverage = 0.0;
    float total = 0.0;
    for (int tap = -8; tap <= 8; tap++) {
        // Standard deviation 3.2 taps: the taps reach 2.5 deviations to each side.
        float weight = exp(-float(tap * tap) / 20.48);
        coverage += weight * texture(source, qt_TexCoord0 + float(tap) * tapStep).a;
        total += weight;
    }
    coverage /= total;
    if (toned < 0.5) {
        fragColor = vec4(coverage);
        return;
    }
    vec4 behind = texture(ground, qt_TexCoord0);
    float bright = deepen * smoothstep(brightFrom, brightUntil, dot(behind.rgb, vec3(0.2126, 0.7152, 0.0722)));
    float strength = mix(coverage * tint.a, min(coverage * brightGain, brightCap), bright);
    fragColor = vec4(tint.rgb, 1.0) * (strength * qt_Opacity);
}
