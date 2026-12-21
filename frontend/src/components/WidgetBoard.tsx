import { useEffect, useMemo, useRef, useState, type PointerEvent, type ReactNode } from 'react';
import { GripHorizontal, Hand, LocateFixed, Minus, Plus, Scan } from 'lucide-react';

export type BoardTile = { id: string; title: string; wide: boolean; height: number; content: ReactNode };
export type Size = { width: number; height: number };
export type Pos = { x: number; y: number };
type Camera = { x: number; y: number; zoom: number };
type Box = Size & Pos;
type Pointer = { id: number; x: number; y: number };

const MARGIN = 20;
const GAP = 14;
const HOME: Camera = { x: 0, y: 0, zoom: 1 };
const MIN_SIZE: Size = { width: 150, height: 150 };
const ACCOUNT_ID = '__account_card__';
const PROFILE_ID = '__profile_panel__';

function canScroll(target: EventTarget | null, dx: number, dy: number) {
  if (!(target instanceof Element)) return false;
  for (let node = target.closest<HTMLElement>('.table-scroll, .account-disclosure ul, .board-card-scroll'); node;) {
    if (Math.abs(dx) > Math.abs(dy)) {
      const canMove = dx < 0 ? node.scrollLeft > 0 : node.scrollWidth - node.clientWidth - node.scrollLeft > 1;
      if (canMove) return true;
    } else {
      const canMove = dy < 0 ? node.scrollTop > 0 : node.scrollHeight - node.clientHeight - node.scrollTop > 1;
      if (canMove) return true;
    }
    node = node.parentElement?.closest<HTMLElement>('.board-card-scroll') ?? null;
  }
  return false;
}

/**
 * Starting space:
 * - Column 0 (top-left): compact Account Details card (Name, inner CIF/Acc/Date box).
 * - Columns 1–3 (directly alongside it): full monochrome Customer Profile panel.
 * - Generated widgets pack horizontally side-by-side underneath in crisp 4-column bento masonry!
 */
function packBentoColumns(
  accountHeight: number,
  profileHeight: number,
  hasProfile: boolean,
  tiles: BoardTile[],
  sizes: Record<string, Size>,
  positions: Record<string, Pos>,
  viewportWidth: number,
): { accountBox: Box; profileBox: Box | null; tileBoxes: Box[] } {
  const usable = Math.max(980, viewportWidth - MARGIN * 2);
  const colCount = 4;
  const baseCol = Math.max(250, Math.min(340, Math.floor((usable - GAP * (colCount - 1)) / colCount)));
  const colWidths = [
    Math.min(300, Math.max(245, baseCol - 18)),
    Math.max(280, baseCol + 14),
    Math.max(265, baseCol - 6),
    Math.max(295, baseCol + 10),
  ];
  const colXs: number[] = [];
  let cursorX = MARGIN;
  for (let c = 0; c < colCount; c += 1) {
    colXs.push(cursorX);
    cursorX += colWidths[c] + GAP;
  }

  const accSize: Size = sizes[ACCOUNT_ID] ?? { width: colWidths[0], height: accountHeight };
  const accPos: Pos = positions[ACCOUNT_ID] ?? { x: colXs[0], y: MARGIN };
  const accountBox: Box = { ...accSize, ...accPos };

  let profileBox: Box | null = null;
  let colBottoms: number[];

  if (hasProfile) {
    const spanW = colWidths[1] + GAP + colWidths[2] + GAP + colWidths[3];
    const pSize: Size = sizes[PROFILE_ID] ?? { width: spanW, height: profileHeight };
    const pPos: Pos = positions[PROFILE_ID] ?? { x: colXs[1], y: MARGIN };
    profileBox = { ...pSize, ...pPos };
    const topRowBottom = Math.max(accountBox.y + accountBox.height, profileBox.y + profileBox.height) + GAP;
    colBottoms = [topRowBottom, topRowBottom, topRowBottom, topRowBottom];
  } else {
    colBottoms = [accountBox.y + accountBox.height + GAP, MARGIN, MARGIN, MARGIN];
  }

  const tileBoxes: Box[] = tiles.map((tile, idx) => {
    const savedPos = positions[tile.id];
    const savedSize = sizes[tile.id];

    let targetCol: number;
    if (!hasProfile && idx < 3) {
      targetCol = idx + 1;
    } else if (hasProfile && idx < 4) {
      targetCol = idx;
    } else {
      targetCol = 0;
      for (let c = 1; c < colCount; c += 1) {
        if (colBottoms[c] < colBottoms[targetCol] - 12) targetCol = c;
      }
    }

    const isTall = tile.wide || idx % 3 === 0;
    const isShort = tile.height <= 265;
    const defaultH = isShort ? 230 : isTall ? 400 : 310;
    const width = savedSize?.width ?? colWidths[targetCol];
    const height = savedSize?.height ?? Math.max(200, Math.min(540, defaultH));

    const pos = savedPos ?? { x: colXs[targetCol], y: colBottoms[targetCol] };
    if (!savedPos) colBottoms[targetCol] = pos.y + height + GAP;
    return { ...pos, width, height };
  });

  return { accountBox, profileBox, tileBoxes };
}

export function WidgetBoard({
  account,
  profileCard,
  tiles,
  sizes,
  positions,
  onResize,
  onMove,
  reveal,
}: {
  account?: ReactNode;
  profileCard?: ReactNode;
  tiles: BoardTile[];
  sizes: Record<string, Size>;
  positions: Record<string, Pos>;
  onResize: (id: string, size: Size) => void;
  onMove: (id: string, pos: Pos) => void;
  reveal: { id: string } | null;
}) {
  const [camera, setCamera] = useState(HOME);
  const [viewportWidth, setViewportWidth] = useState(0);
  const [accountHeight, setAccountHeight] = useState(290);
  const [profileHeight, setProfileHeight] = useState(310);
  const [panning, setPanning] = useState(false);
  const [handMode, setHandMode] = useState(false);
  const [resizeDraft, setResizeDraft] = useState<(Size & { tile: string }) | null>(null);
  const [moveDraft, setMoveDraft] = useState<(Pos & { tile: string }) | null>(null);

  const viewport = useRef<HTMLDivElement>(null);
  const accountRef = useRef<HTMLDivElement>(null);
  const profileRef = useRef<HTMLDivElement>(null);
  const boardDrag = useRef<Pointer | null>(null);
  const cardDrag = useRef<(Pointer & { tile: string; original: Pos; draft: Pos }) | null>(null);
  const resizeDrag = useRef<(Pointer & { tile: string; original: Size; draft: Size }) | null>(null);
  const cardNodes = useRef(new Map<string, HTMLDivElement>());

  const { accountBox, profileBox, tileBoxes } = useMemo(
    () => packBentoColumns(accountHeight, profileHeight, Boolean(profileCard), tiles, sizes, positions, viewportWidth || 1280),
    [accountHeight, profileHeight, profileCard, tiles, sizes, positions, viewportWidth],
  );

  useEffect(() => {
    const frame = viewport.current;
    if (!frame) return;
    const observer = new ResizeObserver(() => {
      setViewportWidth(frame.clientWidth);
      if (accountRef.current) setAccountHeight(accountRef.current.offsetHeight);
      if (profileRef.current) setProfileHeight(profileRef.current.offsetHeight);
    });
    observer.observe(frame);
    if (accountRef.current) observer.observe(accountRef.current);
    if (profileRef.current) observer.observe(profileRef.current);
    return () => observer.disconnect();
  }, [account, profileCard]);

  useEffect(() => {
    const frame = viewport.current;
    if (!frame) return;
    const onWheel = (event: WheelEvent) => {
      if (event.ctrlKey || event.metaKey) {
        event.preventDefault();
        const delta = event.deltaY < 0 ? 0.08 : -0.08;
        setCamera(current => {
          const zoom = Math.min(2, Math.max(0.2, Math.round((current.zoom + delta) * 100) / 100));
          const ratio = zoom / current.zoom;
          const rect = frame.getBoundingClientRect();
          const px = event.clientX - rect.left;
          const py = event.clientY - rect.top;
          return { x: px + (current.x - px) * ratio, y: py + (current.y - py) * ratio, zoom };
        });
        return;
      }
      const factor = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? frame.clientHeight : 1;
      const dx = (event.shiftKey && !event.deltaX ? event.deltaY : event.deltaX) * factor;
      const dy = (event.shiftKey && !event.deltaX ? 0 : event.deltaY) * factor;
      if (canScroll(event.target, dx, dy)) return;
      event.preventDefault();
      setCamera(current => ({ ...current, x: current.x - dx, y: current.y - dy }));
    };
    frame.addEventListener('wheel', onWheel, { passive: false });
    return () => frame.removeEventListener('wheel', onWheel);
  }, []);

  useEffect(() => {
    if (!reveal) return;
    const frame = requestAnimationFrame(() => {
      const bounds = viewport.current?.getBoundingClientRect();
      const tile = cardNodes.current.get(reveal.id)?.getBoundingClientRect();
      if (!bounds || !tile || boardDrag.current || cardDrag.current || resizeDrag.current) return;
      const dx = tile.left < bounds.left + MARGIN
        ? bounds.left + MARGIN - tile.left
        : tile.right > bounds.right - MARGIN
          ? bounds.right - MARGIN - tile.right
          : 0;
      const dy = tile.top < bounds.top + MARGIN
        ? bounds.top + MARGIN - tile.top
        : tile.top + Math.min(tile.height, 220) > bounds.bottom - 52
          ? bounds.bottom - 56 - (tile.top + Math.min(tile.height, 220))
          : 0;
      if (dx || dy) setCamera(current => ({ ...current, x: current.x + dx, y: current.y + dy }));
    });
    return () => cancelAnimationFrame(frame);
  }, [reveal]);

  function zoomBy(amount: number) {
    const frame = viewport.current;
    if (!frame) return;
    setCamera(current => {
      const zoom = Math.min(2, Math.max(0.2, Math.round((current.zoom + amount) * 100) / 100));
      const ratio = zoom / current.zoom;
      const x = frame.clientWidth / 2;
      const y = frame.clientHeight / 2;
      return { x: x + (current.x - x) * ratio, y: y + (current.y - y) * ratio, zoom };
    });
  }

  function fit() {
    const frame = viewport.current;
    const all = [
      ...(account ? [accountBox] : []),
      ...(profileBox ? [profileBox] : []),
      ...tileBoxes,
    ];
    if (!frame || !all.length) return;
    const minX = Math.min(...all.map(b => b.x));
    const minY = Math.min(...all.map(b => b.y));
    const maxX = Math.max(...all.map(b => b.x + b.width));
    const maxY = Math.max(...all.map(b => b.y + b.height));
    const w = Math.max(100, maxX - minX);
    const h = Math.max(100, maxY - minY);
    const zoom = Math.max(0.2, Math.min(1, (frame.clientWidth - MARGIN * 2) / w, (frame.clientHeight - MARGIN * 2) / h));
    setCamera({
      x: (frame.clientWidth - w * zoom) / 2 - minX * zoom,
      y: (frame.clientHeight - h * zoom) / 2 - minY * zoom,
      zoom,
    });
  }

  function normalizedSize(width: number, height: number): Size {
    return {
      width: Math.max(MIN_SIZE.width, Math.min(1800, Math.round(width))),
      height: Math.max(MIN_SIZE.height, Math.min(1100, Math.round(height))),
    };
  }

  const panHandlers = {
    onPointerDown(event: PointerEvent<HTMLDivElement>) {
      if (event.button !== 0 || boardDrag.current) return;
      boardDrag.current = { id: event.pointerId, x: event.clientX, y: event.clientY };
      event.currentTarget.setPointerCapture(event.pointerId);
      viewport.current?.focus({ preventScroll: true });
      setPanning(true);
    },
    onPointerMove(event: PointerEvent<HTMLDivElement>) {
      const point = boardDrag.current;
      if (point?.id !== event.pointerId) return;
      const dx = event.clientX - point.x;
      const dy = event.clientY - point.y;
      point.x = event.clientX;
      point.y = event.clientY;
      setCamera(current => ({ ...current, x: current.x + dx, y: current.y + dy }));
    },
    onLostPointerCapture() {
      boardDrag.current = null;
      setPanning(false);
    },
  };

  function startCardDrag(tileId: string, original: Pos) {
    return {
      onPointerDown(event: PointerEvent<HTMLElement>) {
        if (event.button !== 0 || cardDrag.current) return;
        const target = event.target as HTMLElement;
        if (target.closest('button, input, select, textarea, a, summary')) return;
        event.stopPropagation();
        cardDrag.current = { id: event.pointerId, tile: tileId, x: event.clientX, y: event.clientY, original, draft: original };
        event.currentTarget.setPointerCapture(event.pointerId);
        setMoveDraft({ ...original, tile: tileId });
      },
      onPointerMove(event: PointerEvent<HTMLElement>) {
        const start = cardDrag.current;
        if (start?.id !== event.pointerId || start.tile !== tileId) return;
        const nextPos = {
          x: Math.round(start.original.x + (event.clientX - start.x) / camera.zoom),
          y: Math.round(start.original.y + (event.clientY - start.y) / camera.zoom),
        };
        start.draft = nextPos;
        setMoveDraft({ ...nextPos, tile: tileId });
      },
      onLostPointerCapture() {
        const current = cardDrag.current;
        cardDrag.current = null;
        setMoveDraft(null);
        if (current && (current.draft.x !== current.original.x || current.draft.y !== current.original.y)) {
          onMove(current.tile, current.draft);
        }
      },
    };
  }

  return (
    <div
      className="widget-board"
      ref={viewport}
      tabIndex={0}
      role="region"
      aria-label="Infinite bento widget board"
      aria-describedby="board-help"
      onKeyDown={event => {
        if (event.target !== event.currentTarget) return;
        const step = event.shiftKey ? 180 : 64;
        const direction: Record<string, [number, number]> = {
          ArrowLeft: [step, 0], ArrowRight: [-step, 0], ArrowUp: [0, step], ArrowDown: [0, -step],
        };
        if (event.key === '+' || event.key === '=') { event.preventDefault(); zoomBy(0.1); }
        else if (event.key === '-') { event.preventDefault(); zoomBy(-0.1); }
        else if (event.key === ' ') { event.preventDefault(); setHandMode(current => !current); }
        else if (event.key === 'Home') { event.preventDefault(); setCamera(HOME); }
        else if (direction[event.key]) {
          event.preventDefault();
          const [x, y] = direction[event.key];
          setCamera(current => ({ ...current, x: current.x + x, y: current.y + y }));
        }
      }}
    >
      <span id="board-help" className="visually-hidden">
        Click and drag blank white space to pan infinitely. Drag any card handle to reposition widgets freely. Home resets the view.
      </span>

      <div className="board-background" aria-hidden="true" data-dragging={panning} {...panHandlers} />

      <div
        className="board-world"
        style={{ transform: `translate3d(${camera.x}px, ${camera.y}px, 0) scale(${camera.zoom})` }}
      >
        {account && (() => {
          const preview = moveDraft?.tile === ACCOUNT_ID ? moveDraft : accountBox;
          return (
            <div
              ref={accountRef}
              className="board-card board-account"
              data-moving={moveDraft?.tile === ACCOUNT_ID}
              style={{ left: preview.x, top: preview.y, width: accountBox.width }}
            >
              <div
                className="card-drag-strip"
                title="Drag to move account card"
                aria-label="Drag to reposition account card"
                {...startCardDrag(ACCOUNT_ID, { x: accountBox.x, y: accountBox.y })}
              >
                <GripHorizontal size={13} aria-hidden="true" />
              </div>
              {account}
            </div>
          );
        })()}

        {profileCard && profileBox && (() => {
          const preview = moveDraft?.tile === PROFILE_ID ? moveDraft : profileBox;
          return (
            <div
              ref={profileRef}
              className="board-card board-profile-card"
              data-moving={moveDraft?.tile === PROFILE_ID}
              style={{ left: preview.x, top: preview.y, width: profileBox.width }}
            >
              <div
                className="card-drag-strip"
                title="Drag to move profile panel"
                aria-label="Drag to reposition customer profile panel"
                {...startCardDrag(PROFILE_ID, { x: profileBox.x, y: profileBox.y })}
              >
                <GripHorizontal size={13} aria-hidden="true" />
              </div>
              {profileCard}
            </div>
          );
        })()}

        {tiles.map((tile, index) => {
          const box = tileBoxes[index];
          if (!box) return null;
          const rPreview = resizeDraft?.tile === tile.id ? resizeDraft : null;
          const mPreview = moveDraft?.tile === tile.id ? moveDraft : null;
          const size = rPreview ?? box;
          const pos = mPreview ?? box;

          return (
            <div
              key={tile.id}
              className="board-card board-tile reveal-card"
              data-resizing={Boolean(rPreview)}
              data-moving={Boolean(mPreview)}
              style={{
                left: pos.x,
                top: pos.y,
                width: size.width,
                height: size.height,
                animationDelay: `${Math.min(index * 45, 220)}ms`,
              }}
              ref={element => {
                if (element) cardNodes.current.set(tile.id, element);
                else cardNodes.current.delete(tile.id);
              }}
            >
              <div
                className="tile-drag-bar"
                title="Drag to move widget anywhere"
                aria-label={'Move ' + tile.title}
                {...startCardDrag(tile.id, { x: box.x, y: box.y })}
              >
                <GripHorizontal size={13} aria-hidden="true" />
              </div>
              <div className="board-card-scroll">{tile.content}</div>
              {rPreview && (
                <span className="size-readout mono" aria-hidden="true">
                  {size.width} × {size.height}
                </span>
              )}
              <button
                type="button"
                className="resize-handle"
                title="Drag to resize"
                aria-label={'Resize ' + tile.title}
                onPointerDown={event => {
                  if (event.button !== 0 || resizeDrag.current) return;
                  event.stopPropagation();
                  const initial = { width: box.width, height: box.height };
                  resizeDrag.current = {
                    id: event.pointerId, tile: tile.id, x: event.clientX, y: event.clientY, original: initial, draft: initial,
                  };
                  event.currentTarget.setPointerCapture(event.pointerId);
                  setResizeDraft({ ...initial, tile: tile.id });
                }}
                onPointerMove={event => {
                  const start = resizeDrag.current;
                  if (start?.id !== event.pointerId || start.tile !== tile.id) return;
                  start.draft = normalizedSize(
                    start.original.width + (event.clientX - start.x) / camera.zoom,
                    start.original.height + (event.clientY - start.y) / camera.zoom,
                  );
                  setResizeDraft({ ...start.draft, tile: tile.id });
                }}
                onLostPointerCapture={() => {
                  const current = resizeDrag.current;
                  resizeDrag.current = null;
                  setResizeDraft(null);
                  if (current && (current.draft.width !== current.original.width || current.draft.height !== current.original.height)) {
                    onResize(current.tile, current.draft);
                  }
                }}
                onKeyDown={event => {
                  const step = event.altKey ? 1 : event.shiftKey ? 32 : 8;
                  const changes: Record<string, [number, number]> = {
                    ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step],
                  };
                  if (!changes[event.key]) return;
                  event.preventDefault();
                  const [width, height] = changes[event.key];
                  onResize(tile.id, normalizedSize(box.width + width, box.height + height));
                }}
              />
            </div>
          );
        })}
      </div>

      {handMode && <div className="board-pan-shield" aria-hidden="true" data-dragging={panning} {...panHandlers} />}

      <div className="board-tools" role="group" aria-label="Infinite board controls">
        <button type="button" className="icon-button quiet" onClick={() => setHandMode(c => !c)} aria-pressed={handMode} aria-label="Pan tool" title="Pan tool (Space)">
          <Hand size={14} />
        </button>
        <span className="board-tool-divider" />
        <button type="button" className="icon-button quiet" onClick={() => zoomBy(-0.1)} disabled={camera.zoom <= 0.2} aria-label="Zoom out" title="Zoom out">
          <Minus size={14} />
        </button>
        <output className="mono" aria-label="Board zoom">{Math.round(camera.zoom * 100)}%</output>
        <button type="button" className="icon-button quiet" onClick={() => zoomBy(0.1)} disabled={camera.zoom >= 2} aria-label="Zoom in" title="Zoom in">
          <Plus size={14} />
        </button>
        <span className="board-tool-divider" />
        <button type="button" className="icon-button quiet" onClick={() => setCamera(HOME)} aria-label="Reset view" title="Reset view (Home)">
          <LocateFixed size={14} />
        </button>
        <button type="button" className="icon-button quiet" onClick={fit} aria-label="Fit all widgets" title="Fit all widgets">
          <Scan size={14} />
        </button>
      </div>
    </div>
  );
}
