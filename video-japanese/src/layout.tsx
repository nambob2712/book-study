import type {CSSProperties, ReactNode} from 'react';
import {AbsoluteFill, CanvasImage, Easing, Interactive, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {loadFont} from '@remotion/fonts';

loadFont({family: 'Noto Sans JP', url: staticFile('fonts/noto-sans-jp.ttf'), weight: '400'});
loadFont({family: 'Noto Sans JP', url: staticFile('fonts/noto-sans-jp.ttf'), weight: '700'});

export const Stage = ({children, chapter}: {children: ReactNode; chapter: string}) => (
  <AbsoluteFill style={{background: '#fbfaf4', color: '#172b3b', fontFamily: 'Noto Sans JP, sans-serif', overflow: 'hidden'}}>
    <style>{`.ja-captions * { font-family: 'Noto Sans JP', sans-serif !important; font-size: 43px !important; line-height: 1.5 !important; }`}</style>
    <div style={{position: 'absolute', left: 110, top: 50, display: 'flex', alignItems: 'center', gap: 18}}>
      <CanvasImage src={staticFile('images/badge.svg')} style={{width: 52, height: 52}} />
      <span style={{fontSize: 32, fontWeight: 700}}>Book Keeper</span>
    </div>
    <div style={{position: 'absolute', right: 110, top: 61, fontSize: 27, color: '#516572'}}>{chapter}</div>
    {children}
  </AbsoluteFill>
);

export const Reveal = ({children, style}: {children: ReactNode; style?: CSSProperties}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return <Interactive.Div name="Scene content" premountFor={fps} style={{
    position: 'absolute', inset: 0, ...style,
    opacity: interpolate(frame, [0, 0.6 * fps], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}),
    translate: interpolate(frame, [0, 0.6 * fps], ['0px 14px', '0px 0px'], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.bezier(0.16, 1, 0.3, 1)}),
  }}>{children}</Interactive.Div>;
};

export const Shot = ({file, left = 110, top = 230, width = 1700, height = 620, imageWidth, x = 0, y = 0}: {
  file: string; left?: number; top?: number; width?: number; height?: number; imageWidth?: number; x?: number; y?: number;
}) => {
  const frame = useCurrentFrame();
  const {durationInFrames, fps} = useVideoConfig();
  return <div style={{position: 'absolute', left, top, width, height, overflow: 'hidden', border: '1px solid #b8c6cc', background: '#ffffff'}}>
    <CanvasImage name="Application screenshot" src={staticFile(`images/${file}`)} premountFor={fps} style={{
      position: 'absolute', left: x, top: y, width: imageWidth ?? width, maxWidth: 'none',
      transformOrigin: '50% 40%',
      scale: interpolate(frame, [0, durationInFrames], [1, 1.025], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', output: 'perceptual-scale'}),
    }} />
  </div>;
};

export const SourceNote = ({children}: {children: ReactNode}) => <div style={{position: 'absolute', left: 112, top: 816, right: 112, color: '#435b68', fontSize: 26, lineHeight: 1.4}}>{children}</div>;
