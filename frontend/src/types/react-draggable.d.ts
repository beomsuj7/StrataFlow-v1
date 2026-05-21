declare module 'react-draggable' {
  import { Component, ReactNode, RefObject } from 'react'

  interface DraggableData {
    node: HTMLElement
    x: number
    y: number
    deltaX: number
    deltaY: number
    lastX: number
    lastY: number
  }

  interface DraggableEventHandler {
    (e: MouseEvent | TouchEvent, data: DraggableData): void | false
  }

  interface DraggableProps {
    allowAnyClick?: boolean
    allowMobileScroll?: boolean
    axis?: 'both' | 'x' | 'y' | 'none'
    bounds?: { left?: number; top?: number; right?: number; bottom?: number } | string | false
    cancel?: string
    children?: ReactNode
    defaultClassName?: string
    defaultClassNameDragging?: string
    defaultClassNameDragged?: string
    defaultPosition?: { x: number; y: number }
    disabled?: boolean
    enableUserSelectHack?: boolean
    grid?: [number, number]
    handle?: string
    nodeRef?: RefObject<HTMLElement | null>
    offsetParent?: HTMLElement
    onDrag?: DraggableEventHandler
    onMouseDown?: (e: MouseEvent) => void
    onStart?: DraggableEventHandler
    onStop?: DraggableEventHandler
    position?: { x: number; y: number }
    positionOffset?: { x: number | string; y: number | string }
    scale?: number
  }

  export default class Draggable extends Component<DraggableProps> {}

  export class DraggableCore extends Component<DraggableProps> {}
}
