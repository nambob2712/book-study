import {Interactive, useCurrentFrame, useVideoConfig} from 'remotion';
import {Reveal, Shot, SourceNote, Stage} from '../layout';
import timing from '../timing.json';

export const PracticeVisual = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const example = frame / fps * 1000 >= timing.scenes[5].captions[4].startMs;
  return <Stage chapter="学びを確かめる · 06 / 07"><Reveal>
    <Interactive.Div name="Practice title" premountFor={fps} style={{position: 'absolute', left: 110, top: 128, fontSize: 69, fontWeight: 700}}>{example ? '例題を、一歩ずつたどる。' : '自分の言葉で答え、原文と比べる。'}</Interactive.Div>
    <Shot file={example ? 'deconstruct.png' : 'quiz.png'} top={250} height={550} imageWidth={1700} y={example ? -170 : -130} />
    <SourceNote>{example ? '例題を分解する操作画面 · テスト用の本・サンプル回答' : '実際のAPI確認画面 · Think Python, 2nd Edition · Allen B. Downey · CC BY-NC 3.0'}</SourceNote>
  </Reveal></Stage>;
};
