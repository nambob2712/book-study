import {Interactive, useVideoConfig} from 'remotion';
import {Reveal, Shot, Stage} from '../layout';

export const IntroVisual = () => {
  const {fps} = useVideoConfig();
  return <Stage chapter="はじめに · 01 / 07"><Reveal>
    <Interactive.Div name="Opening title" premountFor={fps} style={{position: 'absolute', left: 110, top: 235, fontSize: 88, fontWeight: 700, lineHeight: 1.55, letterSpacing: '-2px'}}>答えの根拠を、<br />原文で確かめる。</Interactive.Div>
    <Interactive.Div name="Opening explanation" premountFor={fps} style={{position: 'absolute', left: 118, top: 620, width: 690, fontSize: 38, lineHeight: 1.8, color: '#435b68'}}>英語のPDFを読み、<br />原文を確かめながら学ぶ。</Interactive.Div>
    <Shot file="quiz.png" left={900} top={185} width={905} height={600} imageWidth={1350} x={-430} y={-40} />
    <div style={{position: 'absolute', left: 905, top: 807, fontSize: 24, color: '#435b68'}}>実際の確認画面 · Think Python, 2nd Edition</div>
  </Reveal></Stage>;
};
