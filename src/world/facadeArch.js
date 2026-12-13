// GLSL for the architectural facades (profiles in architecture.js).
// Everything is driven by per-instance numbers:
//   vProf  = floorH, colW, winW, winH
//   vProf2 = winB, groundH, packed (wall + ground*16 + party*64), sink
//   vTrim  = trim rgb, upper storeys
// so window bays fit each face exactly and agree with the modelled sills,
// hoods and balconies that BuildingDetail.js adds near the camera.
export const archFacadeGLSL = /* glsl */ `
  varying vec4 vProf;
  varying vec4 vProf2;
  varying vec4 vTrim;
  float aNoise( vec2 p ) {
    vec2 i = floor( p ), f = fract( p );
    f = f * f * ( 3.0 - 2.0 * f );
    float a = fHash( i ), b = fHash( i + vec2( 1.0, 0.0 ) ), c = fHash( i + vec2( 0.0, 1.0 ) ), d = fHash( i + vec2( 1.0, 1.0 ) );
    return mix( mix( a, b, f.x ), mix( c, d, f.x ), f.y );
  }
  // wall material: 0 plaster, 1 brick, 2 ashlar, 3 vertical boards,
  // 4 chalet (rubble stone below groundH, horizontal planks above), 5 adobe,
  // 6 plaster with monsoon streaks
  vec3 archWall( float k, vec3 tint, float hc, float yy, float gH, float seed, float detail ) {
    float n1 = aNoise( vec2( hc, yy ) * 0.31 + seed * 17.0 );
    float n2 = aNoise( vec2( hc, yy ) * 2.7 + seed * 5.0 );
    vec3 c = tint * ( 0.9 + 0.13 * n1 + 0.05 * n2 );
    if ( k < 0.5 ) {
      c *= 1.0 - 0.06 * smoothstep( 0.6, 0.9, aNoise( vec2( hc * 0.6, yy * 0.15 ) + seed * 3.0 ) );
    } else if ( k < 1.5 ) {
      float row = floor( yy / 0.077 );
      float bx = hc / 0.225 + 0.5 * mod( row, 2.0 );
      float mort = max( 1.0 - smoothstep( 0.0, 0.14, fract( yy / 0.077 ) ), 1.0 - smoothstep( 0.0, 0.06, fract( bx ) ) );
      float bv = fHash( vec2( floor( bx ), row ) + seed );
      vec3 brick = tint * ( 0.8 + 0.35 * bv ) * ( 0.92 + 0.12 * n1 );
      vec3 b = mix( brick, vec3( 0.62, 0.6, 0.56 ), mort * 0.8 );
      c = mix( tint * ( 0.95 + 0.1 * n1 ), b, detail );
    } else if ( k < 2.5 ) {
      float row = floor( yy / 0.46 );
      float bx = hc / 0.95 + 0.37 * mod( row, 3.0 );
      float joint = max( 1.0 - smoothstep( 0.0, 0.035, fract( yy / 0.46 ) ), 1.0 - smoothstep( 0.0, 0.018, fract( bx ) ) );
      float bv = fHash( vec2( floor( bx ), row ) + seed * 3.0 );
      vec3 st = tint * ( 0.9 + 0.16 * bv ) * ( 0.92 + 0.12 * n1 );
      c = mix( c, st * ( 1.0 - 0.28 * joint ), detail );
    } else if ( k < 3.5 ) {
      float bf = fract( hc / 0.19 );
      float groove = 1.0 - smoothstep( 0.0, 0.08, bf ) * smoothstep( 1.0, 0.92, bf );
      float bv = fHash( vec2( floor( hc / 0.19 ), seed ) );
      c = mix( c, tint * ( 0.93 + 0.1 * bv ) * ( 1.0 - 0.32 * groove ), detail );
    } else if ( k < 4.5 ) {
      if ( yy < gH ) {
        vec2 sp = vec2( hc / 0.7, yy / 0.42 );
        sp.x += 0.5 * mod( floor( sp.y ), 2.0 ) + 0.3 * aNoise( sp * 1.3 );
        float edge = min( min( fract( sp.x ), 1.0 - fract( sp.x ) ), min( fract( sp.y ), 1.0 - fract( sp.y ) ) );
        vec3 stone = vec3( 0.6, 0.58, 0.54 ) * ( 0.78 + 0.35 * fHash( floor( sp ) + seed ) );
        c = mix( vec3( 0.58, 0.56, 0.52 ), stone * ( 0.55 + 0.45 * smoothstep( 0.0, 0.12, edge ) ), detail );
      } else {
        float pf = fract( yy / 0.24 );
        float groove = 1.0 - smoothstep( 0.0, 0.1, pf ) * smoothstep( 1.0, 0.85, pf );
        float grain = aNoise( vec2( hc * 0.8, yy * 9.0 ) );
        c = tint * ( 0.85 + 0.2 * grain ) * ( 1.0 - 0.35 * groove * detail );
        // sun-darkened timber higher up
        c *= 0.92 + 0.1 * smoothstep( gH + 6.0, gH, yy );
      }
    } else if ( k < 5.5 ) {
      c = tint * ( 0.86 + 0.22 * n1 + 0.06 * n2 );
      c *= 0.88 + 0.12 * smoothstep( 0.0, 1.2, yy );
    } else {
      // concrete-frame plaster after many monsoons: streaks under every ledge,
      // black-green mould patches, a damp band at the bottom
      float s = aNoise( vec2( hc * 1.3, yy * 0.05 ) + seed * 9.0 );
      float streak = smoothstep( 0.5, 0.86, s ) * ( 0.6 + 0.4 * aNoise( vec2( hc * 4.0, yy * 0.3 ) ) );
      float mould = smoothstep( 0.62, 0.8, aNoise( vec2( hc, yy ) * 0.18 + seed * 4.0 ) );
      c *= 1.0 - 0.32 * streak - 0.25 * mould;
      c = mix( c, c * vec3( 0.82, 0.86, 0.8 ), mould * 0.6 );
      c *= 0.82 + 0.18 * smoothstep( 0.0, 1.6, yy );
    }
    return c;
  }
  void archFacade( vec3 tint ) {
    vec3 n = normalize( vBNrm );
    float seed = vInfo.y, lit = vInfo.z;
    float floorH = vProf.x, colW = vProf.y, winW = vProf.z, winH = vProf.w;
    float winB = vProf2.x, gH = vProf2.y, packed = vProf2.z, sink = vProf2.w;
    float wallK = mod( packed, 16.0 );
    float groundK = mod( floor( packed / 16.0 ), 4.0 );
    float party = floor( packed / 64.0 + 0.001 );
    vec3 trim = vTrim.rgb;
    float upper = vTrim.w;
    float H = vBScale.y;
    float y = vBPos.y;
    float yy = y - sink;
    gEmit = vec3( 0.0 );
    if ( n.y > 0.5 ) {
      // flat roofs: weathered concrete or bitumen with a lighter parapet edge
      vec2 rp = vBPos.xz;
      float r = aNoise( rp * 0.5 + seed * 9.0 );
      gAlbedo = mix( vec3( 0.42, 0.41, 0.39 ), vec3( 0.3, 0.3, 0.3 ), step( 0.5, fract( seed * 3.3 ) ) ) * ( 0.85 + 0.25 * r );
      vec2 e = 0.5 * vBScale.xz - abs( rp );
      gAlbedo = mix( gAlbedo, tint * 0.85, 1.0 - smoothstep( 0.25, 0.45, min( e.x, e.y ) ) );
      gRough = 0.92;
      gMetal = 0.0;
      return;
    }
    if ( n.y < -0.5 ) { gAlbedo = tint * 0.4; gRough = 1.0; gMetal = 0.0; return; }
    float hc = abs( n.x ) > 0.5 ? vBPos.z : vBPos.x;
    float faceW = abs( n.x ) > 0.5 ? vBScale.z : vBScale.x;
    float faceBit = n.x > 0.5 ? 1.0 : n.x < -0.5 ? 2.0 : n.z > 0.5 ? 4.0 : 8.0;
    bool isParty = mod( floor( party / faceBit + 0.001 ), 2.0 ) > 0.5;
    // window bays fill the face exactly, 0.4 m in from each corner
    float usable = max( 0.5, faceW - 0.8 );
    float nb = max( 1.0, floor( usable / colW ) );
    float bw = usable / nb;
    float bx = ( hc + faceW * 0.5 - 0.4 ) / bw;
    float bayId = floor( bx );
    float fx = fract( bx );
    bool inBays = bx > 0.0 && bx < nb && !isParty;
    float st = ( yy - gH ) / floorH;
    float flId = floor( st );
    float fy = fract( st );
    vec2 fw = fwidth( vec2( bx, st ) );
    float detail = 1.0 - smoothstep( 0.25, 0.8, max( fw.x, fw.y ) );
    vec3 wall = archWall( wallK, tint, hc, yy, gH, seed, detail );
    if ( isParty ) wall *= 0.9 + 0.08 * aNoise( vec2( hc, yy ) * 0.25 );
    float win = 0.0, frame = 0.0, door = 0.0, shopGlass = 0.0, dark = 0.0;
    vec3 doorCol = mix( vec3( 0.28, 0.17, 0.1 ), vec3( 0.12, 0.2, 0.16 ), step( 0.6, fHash( vec2( seed, 3.0 ) ) ) );
    float hw = winW * 0.5;
    float fwX = 0.075 / bw, fwY = 0.075 / floorH;
    if ( inBays && yy >= gH && flId < upper ) {
      win = winMask( fx, 0.5 - hw, 0.5 + hw, fw.x ) * winMask( fy, winB, winB + winH, fw.y );
      float inner = winMask( fx, 0.5 - hw + fwX, 0.5 + hw - fwX, fw.x ) * winMask( fy, winB + fwY, winB + winH - fwY, fw.y );
      // casement split and a transom; sash bar on narrow windows
      float bars = winMask( abs( fx - 0.5 ), -1.0, 0.025 / bw, fw.x ) + winMask( abs( fy - ( winB + winH * 0.62 ) ), -1.0, 0.02 / floorH, fw.y );
      frame = win * ( 1.0 - inner ) + inner * clamp( bars, 0.0, 1.0 );
    } else if ( inBays && yy > 0.0 && yy < gH ) {
      float gy = yy / gH;
      float centre = floor( nb * 0.5 );
      if ( groundK < 0.5 ) {
        // plain ground storey: one tall window per bay (churches and keeps get arched heads)
        win = winMask( fx, 0.5 - hw, 0.5 + hw, fw.x ) * winMask( gy, winB, winB + winH, fw.y * floorH / gH );
        if ( gH > 6.0 ) {
          float rad = hw * bw;
          float dy = ( gy - ( winB + winH ) ) * gH + rad;
          float dx = ( fx - 0.5 ) * bw;
          win *= dy > 0.0 ? 1.0 - smoothstep( rad - 0.05, rad + 0.05, length( vec2( dx, dy ) ) ) : 1.0;
        }
        float inner = winMask( fx, 0.5 - hw + fwX, 0.5 + hw - fwX, fw.x );
        frame = win * ( 1.0 - inner );
      } else if ( groundK < 1.5 ) {
        // shopfronts: stall riser, glazing, a fascia sign band; some shutters down
        float sh = fHash( vec2( bayId, seed * 7.0 ) );
        float g = winMask( fx, 0.05, 0.95, fw.x ) * winMask( yy, 0.45, gH - 1.05, 0.02 );
        float fascia = winMask( yy, gH - 0.95, gH - 0.2, 0.02 );
        vec3 signCol = sh < 0.25 ? vec3( 0.7, 0.12, 0.1 ) : sh < 0.45 ? vec3( 0.1, 0.25, 0.5 ) : sh < 0.6 ? vec3( 0.85, 0.66, 0.12 ) : sh < 0.75 ? vec3( 0.12, 0.38, 0.22 ) : sh < 0.88 ? vec3( 0.92, 0.9, 0.86 ) : vec3( 0.12, 0.12, 0.13 );
        float shutter = step( 0.78, fHash( vec2( bayId + 7.0, seed ) ) );
        float ribs = 0.85 + 0.15 * step( 0.5, fract( yy / 0.09 ) );
        shopGlass = g * ( 1.0 - shutter );
        wall = mix( wall, vec3( 0.2, 0.2, 0.21 ), winMask( yy, 0.0, 0.45, 0.02 ) * winMask( fx, 0.05, 0.95, fw.x ) );
        wall = mix( wall, vec3( 0.5, 0.51, 0.52 ) * ribs, g * shutter );
        wall = mix( wall, signCol, fascia * winMask( fx, 0.03, 0.97, fw.x ) );
        frame = g * ( 1.0 - winMask( fx, 0.08, 0.92, fw.x ) * winMask( yy, 0.5, gH - 1.1, 0.02 ) );
        win = shopGlass;
      } else if ( groundK < 2.5 ) {
        // arcade: arched openings into a shaded loggia
        float rad = 0.38 * bw;
        float spring = gH - 0.45 - rad;
        float dx = ( fx - 0.5 ) * bw;
        float open = winMask( fx, 0.12, 0.88, fw.x ) * step( yy, spring );
        open = max( open, 1.0 - smoothstep( rad - 0.05, rad + 0.05, length( vec2( dx, yy - spring ) ) ) );
        open *= step( 0.0, gH - 0.45 - yy );
        dark = open;
        // shop glazing at the back of the loggia
        shopGlass = open * winMask( fx, 0.2, 0.8, fw.x ) * step( 0.4, yy ) * step( yy, spring );
      } else {
        // residential: a front door in the middle bay, windows elsewhere
        if ( bayId == centre ) {
          float dwf = min( 0.42, 0.62 / bw );
          door = winMask( fx, 0.5 - dwf, 0.5 + dwf, fw.x ) * step( yy, min( 2.4, gH - 0.6 ) );
          frame = door * ( 1.0 - winMask( fx, 0.5 - dwf + 0.05 / bw, 0.5 + dwf - 0.05 / bw, fw.x ) * step( yy, min( 2.35, gH - 0.65 ) ) );
        } else {
          win = winMask( fx, 0.5 - hw, 0.5 + hw, fw.x ) * winMask( yy, 0.9, min( gH - 0.5, 0.9 + winH * floorH ), 0.02 );
          float inner = winMask( fx, 0.5 - hw + fwX, 0.5 + hw - fwX, fw.x ) * winMask( yy, 0.96, min( gH - 0.56, 0.84 + winH * floorH ), 0.02 );
          frame = win * ( 1.0 - inner ) + inner * winMask( abs( fx - 0.5 ), -1.0, 0.025 / bw, fw.x );
        }
      }
    }
    // the far average keeps distant facades from shimmering
    float avgWin = winW * winH * 0.8;
    win = mix( avgWin * step( gH, yy ) * step( flId, upper - 0.5 ) * ( isParty ? 0.0 : 1.0 ), win, detail );
    frame *= detail;
    float wv = fHash( vec2( bayId, flId ) + seed * 13.1 );
    float blind = step( 0.7, fHash( vec2( bayId * 2.3, flId * 1.1 ) + seed * 3.0 ) );
    vec3 glassCol = vec3( 0.07, 0.085, 0.1 ) * ( 0.75 + 0.6 * wv ) + vec3( 0.2, 0.19, 0.17 ) * blind * 0.6;
    // streaks washing down from the sills
    float under = step( gH, yy ) * winMask( fx, 0.5 - hw, 0.5 + hw, fw.x ) * smoothstep( winB, winB - 0.35, fy ) * ( inBays ? 1.0 : 0.0 );
    wall *= 1.0 - 0.1 * under * detail * ( 0.5 + fHash( vec2( bayId, seed ) ) );
    gAlbedo = mix( wall, glassCol, win );
    gAlbedo = mix( gAlbedo, vec3( 0.03, 0.035, 0.04 ), dark * ( 1.0 - shopGlass ) );
    gAlbedo = mix( gAlbedo, vec3( 0.05, 0.06, 0.07 ) + vec3( 0.12, 0.1, 0.07 ) * fHash( vec2( bayId, 5.0 ) + seed ), shopGlass );
    gAlbedo = mix( gAlbedo, doorCol, door );
    gAlbedo = mix( gAlbedo, trim, clamp( frame, 0.0, 1.0 ) * 0.95 );
    // contact shadow at street level and darker corners
    gAlbedo *= mix( 0.6, 1.0, smoothstep( -0.2, 2.5, yy ) );
    gAlbedo *= mix( 0.78, 1.0, smoothstep( 0.0, 1.2, faceW * 0.5 - abs( hc ) ) );
    float glass = max( win, shopGlass );
    gRough = mix( 0.9, 0.06 + wv * 0.08, glass );
    gMetal = mix( 0.0, 0.75, glass );
    if ( uNight > 0.01 ) {
      float on = step( 1.0 - lit * 0.55, fHash( vec2( bayId, flId ) * vec2( 1.7, 3.1 ) + seed * 57.0 + faceBit * 3.3 ) );
      vec3 warm = mix( vec3( 1.0, 0.7, 0.4 ), vec3( 0.95, 0.88, 0.75 ), step( 0.7, fHash( vec2( bayId, flId ) + 9.1 + seed ) ) );
      float level = 0.5 + 0.9 * fHash( vec2( flId, bayId ) + seed );
      vec3 e = warm * on * level * win * ( 1.0 - frame );
      e = mix( vec3( 1.0, 0.8, 0.55 ) * lit * 0.3 * avgWin, e, detail );
      e += vec3( 1.0, 0.85, 0.62 ) * shopGlass * 1.1;
      gEmit = e * uNight * uNight * 0.9;
    }
  }
`;
