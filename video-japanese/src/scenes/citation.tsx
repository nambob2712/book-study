import {Interactive, useVideoConfig} from 'remotion';
import {Reveal, Shot, SourceNote, Stage} from '../layout';

export const CitationVisual = () => {
  const {fps} = useVideoConfig();
  return <Stage chapter="出典を確認 · 03 / 07"><Reveal>
    <Interactive.Div name="Citation title" premountFor={fps} style={{position: 'absolute', left: 110, top: 128, fontSize: 73, fontWeight: 700}}>引用をクリックして、原文へ。</Interactive.Div>
    <Shot file="citation.png" top={255} height={545} imageWidth={1700} y={-20} />
    <SourceNote>操作説明用のサンプル回答 · Think Python, 2nd Edition · Allen B. Downey · CC BY-NC 3.0</SourceNote>
  </Reveal></Stage>;
};
