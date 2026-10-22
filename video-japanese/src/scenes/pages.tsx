import {Interactive, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {Reveal, Stage} from '../layout';

export const PagesVisual = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return <Stage chapter="使い方 · 02 / 07"><Reveal>
    <Interactive.Div name="Page selection title" premountFor={fps} style={{position: 'absolute', left: 110, top: 165, fontSize: 88, fontWeight: 700, lineHeight: 1.5}}>読む範囲を、自分で決める。</Interactive.Div>
    <div style={{position: 'absolute', left: 115, top: 335, fontSize: 37, color: '#435b68'}}>文字を選択できる英語のPDFから、学びたい範囲を選びます。</div>
    <div style={{position: 'absolute', left: 115, top: 445, display: 'flex', gap: 26}}>
      {[1, 2, 3, 4, 5].map((page) => <div key={page} style={{width: 180, height: 247, padding: 26, boxSizing: 'border-box', border: page > 1 && page < 5 ? '3px solid #276684' : '1px solid #b8c6cc', background: page > 1 && page < 5 ? '#ffffff' : '#edece6', color: page > 1 && page < 5 ? '#172b3b' : '#69757d', opacity: interpolate(frame, [(page - 1) * 4, (page - 1) * 4 + 12], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})}}>
        <div style={{fontSize: 45}}>p. {page}</div>
        <div style={{marginTop: 70, fontSize: 28}}>{page > 1 && page < 5 ? '選択する' : '対象外'}</div>
      </div>)}
    </div>
    <div style={{position: 'absolute', left: 1180, top: 468, fontSize: 75, color: '#276684'}}>→</div>
    <div style={{position: 'absolute', left: 1320, top: 445, width: 455, padding: '32px 0', borderTop: '3px solid #276684', borderBottom: '1px solid #b8c6cc'}}>
      <div style={{fontSize: 51, fontWeight: 700}}>AIサービス</div><div style={{fontSize: 34, lineHeight: 1.7, marginTop: 24}}>選んだ本文を使って<br />回答をつくる</div>
    </div>
    <div style={{position: 'absolute', left: 115, top: 754, fontSize: 30, color: '#435b68'}}>範囲指定の説明図 · 選んだ内容は外部のAIサービスへ送信されます</div>
  </Reveal></Stage>;
};
