/* yt3d_raymarch.c — 4K SDF raymarcher for the channel's 3D motion direction.
 *
 * Why C (measured 2026-12-11 on 4 vCPU): EEVEE hangs on llvmpipe, moderngl EGL
 * segfaults, Blender Cycles costs 112 s/frame at 2160p. A hand-written signed
 * distance marcher costs a few seconds per 3840x2160 frame, which is the only
 * way a 4K 3D picture fits inside a GitHub runner's time budget.
 *
 * Scene: a ring tunnel the camera flies through. Every ring is a torus at
 * z = k*spacing, so the distance to the nearest ring is analytic — no BVH, no
 * textures, no disk reads. The camera's z is taken modulo loop, so frame 0 and
 * frame N are the same picture: the loop is seamless by construction.
 *
 * Output: PPM (P6) frames <outdir>/f%05d.ppm for [first, first+count).
 * Build: gcc -O3 -march=native -fopenmp -o yt3d_raymarch yt3d_raymarch.c -lm
 */
#include <math.h>
#include <omp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { float r, g, b; } rgb;

static inline float clampf(float x, float a, float b) { return x < a ? a : (x > b ? b : x); }

static inline uint32_t hash32(uint32_t x) {
    x ^= x >> 16; x *= 0x7feb352dU; x ^= x >> 15; x *= 0x846ca68bU; x ^= x >> 16;
    return x;
}

static inline rgb hue_rgb(float h) {
    h = h - floorf(h);
    float r = fabsf(h * 6.0f - 3.0f) - 1.0f;
    float g = 2.0f - fabsf(h * 6.0f - 2.0f);
    float b = 2.0f - fabsf(h * 6.0f - 4.0f);
    rgb c = { clampf(r, 0, 1), clampf(g, 0, 1), clampf(b, 0, 1) };
    return c;
}

typedef struct {
    int w, h;
    float spacing;
    float loop;      /* world units travelled per loop */
    float fog;
} scene;

typedef struct {
    float ox, oy, oz;   /* camera position */
    float cr, sr;       /* roll cos/sin */
    float aspect;
} cam;

/* Ring properties come from a table built once: calling sinf/cosf three times per
 * ring per march step cost more than the march itself (measured 2026-12-11). */
#define K_MIN (-64)
#define K_MAX 512
typedef struct { float r, thick, ca, sa, hue; } ring_t;
static ring_t RINGS[K_MAX - K_MIN];
static void build_ring_table(void) {
    for (int k = K_MIN; k < K_MAX; k++) {
        float tilt = 0.22f * sinf((float)k * 0.61f);
        RINGS[k - K_MIN].r = 1.55f + 0.55f * sinf((float)k * 1.7f);
        RINGS[k - K_MIN].thick = 0.09f + 0.05f * fabsf(sinf((float)k * 0.9f));
        RINGS[k - K_MIN].ca = cosf(tilt);
        RINGS[k - K_MIN].sa = sinf(tilt);
        RINGS[k - K_MIN].hue = (k % 9 == 0) ? 0.10f : 0.52f + 0.16f * sinf((float)k * 0.45f);
    }
}
static inline const ring_t *ring_at(int k) {
    if (k < K_MIN) k = K_MIN;
    if (k >= K_MAX) k = K_MAX - 1;
    return &RINGS[k - K_MIN];
}

/* The tunnel bends: each ring's centre drifts with z, so the camera flies a curve
 * and the rings read as depth instead of concentric circles. */
static inline float ring_cx(float z) { return 1.6f * sinf(z * 0.11f); }
static inline float ring_cy(float z) { return 1.1f * cosf(z * 0.09f); }

static inline float scene_dist(scene *s, float x, float y, float z, int *ring_out) {
    int k0 = (int)floorf(z / s->spacing);
    float best = 1e9f; int bk = 0;
    for (int k = k0 - 1; k <= k0 + 1; k++) {
        float cz = (float)k * s->spacing;
        const ring_t *rt = ring_at(k);
        float ex = x - ring_cx(cz);
        float ey = y - ring_cy(cz);
        float qz = z - cz;
        float exr = ex * rt->ca + qz * rt->sa;
        float qzr = -ex * rt->sa + qz * rt->ca;
        float rxy = sqrtf(exr * exr + ey * ey);
        float qx = rxy - rt->r;
        float d = sqrtf(qx * qx + qzr * qzr) - rt->thick;
        if (d < best) { best = d; bk = k; }
    }
    if (ring_out) *ring_out = bk;
    return best;
}

/* Value noise, 3 octaves: the nebula behind the tunnel. Called once per pixel. */
static inline float vnoise(float x, float y, float z) {
    int xi = (int)floorf(x), yi = (int)floorf(y), zi = (int)floorf(z);
    float fx = x - xi, fy = y - yi, fz = z - zi;
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy); fz = fz * fz * (3 - 2 * fz);
    float acc = 0.0f;
    for (int dz = 0; dz < 2; dz++)
        for (int dy = 0; dy < 2; dy++)
            for (int dx = 0; dx < 2; dx++) {
                uint32_t h = hash32((uint32_t)(xi + dx) * 374761393U ^
                                    (uint32_t)(yi + dy) * 668265263U ^
                                    (uint32_t)(zi + dz) * 2246822519U);
                float v = (h & 0xffff) / 65535.0f;
                float w = (dx ? fx : 1 - fx) * (dy ? fy : 1 - fy) * (dz ? fz : 1 - fz);
                acc += v * w;
            }
    return acc;
}

static inline rgb nebula(float dx, float dy, float dz) {
    float n = 0.68f * vnoise(dx * 3.1f, dy * 3.1f, dz * 3.1f)
            + 0.32f * vnoise(dx * 8.3f + 11.0f, dy * 8.3f, dz * 8.3f);
    n = powf(n, 2.2f);
    rgb c = { n * 0.16f, n * 0.10f, n * 0.34f };
    return c;
}

/* Stars: hash a quantised view direction. atan2/asin per pixel cost more than the march. */
static inline rgb stars(float dx, float dy, float dz) {
    int u = (int)(dx * 700.0f);
    int v = (int)(dy * 700.0f);
    int w = (int)(dz * 700.0f);
    uint32_t h = hash32((uint32_t)u * 73856093U ^ (uint32_t)v * 19349663U ^ (uint32_t)w * 83492791U);
    float bright = 0.0f;
    if ((h & 0x3ff) == 0) bright = 0.35f + 0.65f * ((h >> 10 & 0xff) / 255.0f);
    rgb c = { bright * 0.85f, bright * 0.92f, bright };
    return c;
}

static rgb shade(scene *s, cam *c, float px, float py, float t) {
    float fx = (2.0f * px / (float)s->w - 1.0f) * c->aspect * 0.50f;
    float fy = (1.0f - 2.0f * py / (float)s->h) * 0.50f;
    float rx = fx * c->cr - fy * c->sr;
    float ry = fx * c->sr + fy * c->cr;
    /* Aim at the tunnel a few units ahead, or the bend walks out of frame. */
    float ax = ring_cx(c->oz + 9.0f) - c->ox;
    float ay = ring_cy(c->oz + 9.0f) - c->oy;
    float dx = rx + ax * 0.07f, dy = ry + ay * 0.07f, dz = 1.0f;
    float inv = 1.0f / sqrtf(dx * dx + dy * dy + dz * dz);
    dx *= inv; dy *= inv; dz *= inv;

    float t0 = 0.05f, tmax = 60.0f;
    rgb col = { 0, 0, 0 };
    float glow = 0.0f;
    int hit = -1;

    for (int i = 0; i < 44; i++) {
        float x = dx * t0 + c->ox;
        float y = dy * t0 + c->oy;
        float z = c->oz + dz * t0;
        int ring = 0;
        float d = scene_dist(s, x, y, z, &ring);
        if (d < 0.0016f * t0) { hit = ring; glow = 1.0f / (0.02f + fabsf(d)); break; }
        float halo = (d < 2.0f) ? expf(-5.0f * d) * 0.045f : 0.0f;
        if (halo > 0.0004f) {
            rgb hc = hue_rgb(ring_at(ring)->hue);
            float pulse = 0.78f + 0.22f * sinf(t * 1.1f + (float)ring * 0.7f);
            col.r += hc.r * halo * pulse; col.g += hc.g * halo * pulse; col.b += hc.b * halo * pulse;
        }
        t0 += fmaxf(d * 0.85f, 0.02f);
        if (t0 > tmax) break;
    }

    if (hit >= 0) {
        rgb hc = hue_rgb(ring_at(hit)->hue);
        float pulse = 0.78f + 0.22f * sinf(t * 1.1f + (float)hit * 0.7f);
        float depth = t0 / tmax;
        float e = 2.4f / (1.0f + 3.2f * depth) * expf(-0.05f * t0);
        col.r += hc.r * e * pulse; col.g += hc.g * e * pulse; col.b += hc.b * e * pulse;
        col.r += 0.004f * glow; col.g += 0.004f * glow; col.b += 0.004f * glow;
    }

    rgb st = stars(dx, dy, dz);
    rgb nb = nebula(dx, dy, dz);
    float fade = expf(-s->fog * fminf(t0, tmax) * 0.25f);
    float v = 0.5f + 0.5f * dy;
    col.r += (st.r + nb.r + 0.020f * (1.0f - v)) * fade;
    col.g += (st.g + nb.g + 0.016f * (1.0f - v)) * fade;
    col.b += (st.b + nb.b + 0.055f * v) * fade;

    float ux = px / (float)s->w - 0.5f, uy = py / (float)s->h - 0.5f;
    float vig = clampf(1.15f - 1.7f * (ux * ux + uy * uy), 0.28f, 1.0f);
    col.r *= vig; col.g *= vig; col.b *= vig;

    rgb out = {
        powf(1.0f - expf(-col.r * 1.7f), 0.85f),
        powf(1.0f - expf(-col.g * 1.7f), 0.85f),
        powf(1.0f - expf(-col.b * 1.7f), 0.85f),
    };
    return out;
}

int main(int argc, char **argv) {
    const char *outdir = "frames";
    int w = 3840, h = 2160, first = 0, count = 1, fps = 30;
    float seconds = 24.0f, spacing = 5.0f, fog = 0.05f;

    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--out") && i + 1 < argc) outdir = argv[++i];
        else if (!strcmp(argv[i], "--w")) w = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--h")) h = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--first")) first = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--count")) count = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--fps")) fps = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--seconds")) seconds = (float)atof(argv[++i]);
        else if (!strcmp(argv[i], "--spacing")) spacing = (float)atof(argv[++i]);
        else if (!strcmp(argv[i], "--fog")) fog = (float)atof(argv[++i]);
        else { fprintf(stderr, "unknown arg %s\n", argv[i]); return 2; }
    }
    build_ring_table();
    scene s = { w, h, spacing, spacing * 8.0f, fog };
    int nframes = fps * (int)seconds;

    #pragma omp parallel for schedule(dynamic)
    for (int f = first; f < first + count; f++) {
        float t = (float)(f % nframes) / (float)fps;
        cam c;
        c.oz = fmodf(t * (s.loop / 24.0f), s.loop);
        /* Fly down the middle of the bend, not beside it, or the composition drifts off-frame. */
        c.ox = ring_cx(c.oz) + 0.22f * sinf(t * 0.55f);
        c.oy = ring_cy(c.oz) + 0.16f * cosf(t * 0.41f);
        float roll = 0.10f * sinf(t * 0.23f);
        c.cr = cosf(roll); c.sr = sinf(roll);
        c.aspect = (float)w / (float)h;

        char path[1024];
        snprintf(path, sizeof(path), "%s/f%05d.ppm", outdir, f);
        FILE *fp = fopen(path, "wb");
        if (!fp) { fprintf(stderr, "cannot write %s\n", path); continue; }
        fprintf(fp, "P6\n%d %d\n255\n", w, h);
        unsigned char *row = malloc((size_t)w * 3);
        if (!row) { fclose(fp); continue; }
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                rgb px = shade(&s, &c, (float)x + 0.5f, (float)y + 0.5f, t);
                row[x * 3 + 0] = (unsigned char)(clampf(px.r, 0, 1) * 255.0f);
                row[x * 3 + 1] = (unsigned char)(clampf(px.g, 0, 1) * 255.0f);
                row[x * 3 + 2] = (unsigned char)(clampf(px.b, 0, 1) * 255.0f);
            }
            fwrite(row, 1, (size_t)w * 3, fp);
        }
        free(row);
        fclose(fp);
    }
    return 0;
}
