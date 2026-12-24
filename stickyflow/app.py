"""Native GTK4/Libadwaita interface."""
from __future__ import annotations
import os
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import gi
gi.require_version('Gtk','4.0')
gi.require_version('Adw','1')
from gi.repository import Gtk, Adw, Gio, GLib, Gdk
from . import APP_ID, __version__
from .store import Store, COLORS
from .reminders import parse_local, next_due
from .transfer import export_text, export_markdown, export_pdf, import_text

PALETTE = {'yellow':'#fff2b3','mint':'#d8f3dc','blue':'#dcefff','lavender':'#ece2ff','pink':'#ffe0eb','peach':'#ffe5d0','grey':'#e8e9eb','white':'#fffdf7'}

class NoteWindow(Adw.ApplicationWindow):
    def __init__(self, app, note_id):
        self.app_ref, self.note_id = app, note_id
        note = app.store.get(note_id)
        super().__init__(application=app, title=note['title'] or 'Untitled note', default_width=note['width'], default_height=note['height'])
        self.set_size_request(280, 240)
        self._save_id = 0
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_content(root)
        header = Adw.HeaderBar()
        root.append(header)
        self.title_entry = Gtk.Entry(placeholder_text='Title', text=note['title'], hexpand=True)
        self.title_entry.add_css_class('title-entry')
        header.set_title_widget(self.title_entry)
        self.title_entry.connect('changed', self.queue_save)
        color_btn = Gtk.MenuButton(icon_name='applications-graphics-symbolic', tooltip_text='Note colour')
        color_pop = Gtk.Popover()
        colors = Gtk.FlowBox(max_children_per_line=4, selection_mode=Gtk.SelectionMode.NONE, margin_top=8, margin_bottom=8, margin_start=8, margin_end=8)
        for color in COLORS:
            b = Gtk.Button(label=color.title())
            b.add_css_class('color-'+color)
            b.connect('clicked', lambda _b,c=color: (self.app_ref.store.update(self.note_id,color=c), self.set_color(c), color_pop.popdown(), self.app_ref.refresh()))
            colors.insert(b,-1)
        color_pop.set_child(colors); color_btn.set_popover(color_pop); header.pack_start(color_btn)
        menu = Gio.Menu()
        for label, action in [('Pin or unpin','win.pin'),('Duplicate','win.duplicate'),('Set reminder','win.remind'),('Category and tags','win.organize'),('Export note','win.export'),('Archive','win.archive'),('Move to Trash','win.trash')]: menu.append(label,action)
        mb = Gtk.MenuButton(icon_name='view-more-symbolic', menu_model=menu)
        header.pack_end(mb)
        for name,callback in [('pin',self.pin),('duplicate',self.duplicate),('remind',self.remind),('organize',self.organize),('export',self.export_note),('archive',self.archive),('trash',self.trash)]:
            action=Gio.SimpleAction.new(name,None); action.connect('activate',callback); self.add_action(action)
        toolbar = Gtk.Box(spacing=4, margin_start=12, margin_end=12, margin_top=6, margin_bottom=6)
        root.append(toolbar)
        for symbol, marker, tip in [('format-text-bold-symbolic','bold','Bold'),('format-text-italic-symbolic','italic','Italic'),('format-text-underline-symbolic','underline','Underline'),('format-text-strikethrough-symbolic','strike','Strikethrough'),('view-list-symbolic','- ','List'),('format-justify-left-symbolic','1. ','Numbered list'),('format-text-highlight-symbolic','highlight','Highlight')]:
            button=Gtk.Button(icon_name=symbol, tooltip_text=tip)
            button.add_css_class('flat'); button.connect('clicked',lambda _b,m=marker:self.format_selection(m)); toolbar.append(button)
        self.scroller=Gtk.ScrolledWindow(vexpand=True)
        root.append(self.scroller)
        self.buffer=Gtk.TextBuffer(); self.buffer.set_enable_undo(True); self.buffer.set_text(note['body'])
        from gi.repository import Pango
        self.format_tags={
            'bold':self.buffer.create_tag('bold',weight=Pango.Weight.BOLD),
            'italic':self.buffer.create_tag('italic',style=Pango.Style.ITALIC),
            'underline':self.buffer.create_tag('underline',underline=Pango.Underline.SINGLE),
            'strike':self.buffer.create_tag('strike',strikethrough=True),
            'highlight':self.buffer.create_tag('highlight',background='#ffe382'),
        }
        try:
            spans=json.loads(note.get('formatting') or '[]')
            for span in spans:
                tag=self.format_tags.get(span.get('style'))
                start=int(span.get('start',0)); end=int(span.get('end',0))
                if tag and 0<=start<end<=self.buffer.get_char_count():
                    self.buffer.apply_tag(tag,self.buffer.get_iter_at_offset(start),self.buffer.get_iter_at_offset(end))
        except (ValueError,TypeError,AttributeError): pass
        self.buffer.connect('changed',self.queue_save)
        self.text=Gtk.TextView(buffer=self.buffer, wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=18,right_margin=18,top_margin=14,bottom_margin=14)
        self.text.add_css_class('note-body')
        self.text.add_css_class('font-'+str(app.store.setting('font_size',15)))
        self.scroller.set_child(self.text)
        keys=Gtk.EventControllerKey()
        keys.connect('key-pressed',self.on_key_pressed)
        self.add_controller(keys)
        self.task_box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4,margin_start=16,margin_end=16,margin_bottom=12)
        if note['kind']=='todo': root.append(self.task_box); self.render_tasks()
        footer=Gtk.Box(spacing=8,margin_start=12,margin_end=12,margin_bottom=10)
        root.append(footer)
        self.meta=Gtk.Label(label='Saved automatically',xalign=0,hexpand=True)
        self.meta.add_css_class('dim-label'); footer.append(self.meta)
        self.set_color(note['color'])
        self.connect('close-request',self.on_close)
        self.app_ref.store.update(note_id,opened=1)

    def set_color(self,color):
        self.add_css_class('sticky-window')
        for c in COLORS: self.remove_css_class('note-'+c)
        self.add_css_class('note-'+color)

    def queue_save(self,*_):
        if self._save_id: GLib.source_remove(self._save_id)
        self.meta.set_label('Saving…')
        self._save_id=GLib.timeout_add(350,self.save)

    def save(self):
        self._save_id=0
        start,end=self.buffer.get_bounds()
        self.app_ref.store.update(self.note_id,title=self.title_entry.get_text(),body=self.buffer.get_text(start,end,True),formatting=json.dumps(self.serialize_formatting()),width=self.get_width(),height=self.get_height())
        self.meta.set_label('Saved automatically')
        self.app_ref.refresh()
        return GLib.SOURCE_REMOVE

    def serialize_formatting(self):
        spans=[]
        length=self.buffer.get_char_count()
        for name,tag in self.format_tags.items():
            active=None
            for offset in range(length+1):
                present=offset<length and self.buffer.get_iter_at_offset(offset).has_tag(tag)
                if present and active is None: active=offset
                elif not present and active is not None:
                    spans.append({'style':name,'start':active,'end':offset})
                    active=None
        return spans

    def format_selection(self,marker):
        if marker in ('- ','1. '):
            it=self.buffer.get_iter_at_mark(self.buffer.get_insert()); it.set_line_offset(0)
            self.buffer.insert(it,marker)
            return
        if not self.buffer.get_has_selection():
            self.meta.set_label('Select text to format it')
            return
        start,end=self.buffer.get_selection_bounds()
        tag=self.format_tags[marker]
        if start.has_tag(tag): self.buffer.remove_tag(tag,start,end)
        else: self.buffer.apply_tag(tag,start,end)
        self.queue_save()

    def on_key_pressed(self,_controller,keyval,_keycode,state):
        if not state & Gdk.ModifierType.CONTROL_MASK: return False
        key=Gdk.keyval_to_lower(keyval)
        if key==Gdk.KEY_b: self.format_selection('bold')
        elif key==Gdk.KEY_i: self.format_selection('italic')
        elif key==Gdk.KEY_u: self.format_selection('underline')
        elif key==Gdk.KEY_z:
            if state & Gdk.ModifierType.SHIFT_MASK:
                if self.buffer.get_can_redo(): self.buffer.redo()
            elif self.buffer.get_can_undo(): self.buffer.undo()
        elif key==Gdk.KEY_d: self.duplicate()
        elif key==Gdk.KEY_w: self.close()
        else: return False
        return True

    def render_tasks(self):
        while child:=self.task_box.get_first_child(): self.task_box.remove(child)
        tasks=self.app_ref.store.tasks(self.note_id)
        done=sum(t['done'] for t in tasks)
        progress=Gtk.Box(spacing=8)
        progress.append(Gtk.Label(label=f'{done} of {len(tasks)} completed',xalign=0,hexpand=True))
        if done:
            clear=Gtk.Button(label='Clear completed')
            clear.add_css_class('flat')
            clear.connect('clicked',lambda *_:(self.app_ref.store.clear_completed(self.note_id),self.render_tasks(),self.app_ref.refresh()))
            progress.append(clear)
        self.task_box.append(progress)
        for task in tasks:
            row=Gtk.Box(spacing=6)
            check=Gtk.CheckButton(label=task['text'],active=bool(task['done']),hexpand=True)
            check.connect('toggled',lambda b,tid=task['id']: (self.app_ref.store.update_task(tid,done=int(b.get_active())), self.render_tasks(),self.app_ref.refresh()))
            row.append(check)
            for icon,direction in [('go-up-symbolic',-1),('go-down-symbolic',1)]:
                move=Gtk.Button(icon_name=icon,tooltip_text='Move task')
                move.add_css_class('flat')
                move.connect('clicked',lambda _b,tid=task['id'],delta=direction:(self.app_ref.store.reorder_task(tid,delta),self.render_tasks()))
                row.append(move)
            delete=Gtk.Button(icon_name='user-trash-symbolic',tooltip_text='Remove task')
            delete.add_css_class('flat'); delete.connect('clicked',lambda _b,tid=task['id']:(self.app_ref.store.delete_task(tid),self.render_tasks(),self.app_ref.refresh()))
            row.append(delete); self.task_box.append(row)
        entry=Gtk.Entry(placeholder_text='Add a task and press Enter')
        entry.connect('activate',lambda e:(self.app_ref.store.add_task(self.note_id,e.get_text().strip()),self.render_tasks(),self.app_ref.refresh()) if e.get_text().strip() else None)
        self.task_box.append(entry)

    def pin(self,*_):
        n=self.app_ref.store.get(self.note_id); self.app_ref.store.update(self.note_id,pinned=0 if n['pinned'] else 1); self.app_ref.refresh()
    def duplicate(self,*_): self.app_ref.open_note(self.app_ref.store.duplicate(self.note_id)); self.app_ref.refresh()
    def archive(self,*_): self.app_ref.store.update(self.note_id,status='archive'); self.close(); self.app_ref.refresh()
    def trash(self,*_): self.app_ref.store.update(self.note_id,status='trash'); self.close(); self.app_ref.refresh()
    def organize(self,*_):
        note=self.app_ref.store.get(self.note_id)
        dialog=Adw.AlertDialog(heading='Organise note',body='Add a category and comma-separated tags.')
        fields=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
        category=Gtk.Entry(placeholder_text='Category',text=note['category'])
        tags=Gtk.Entry(placeholder_text='Tags',text=note['tags'])
        fields.append(category); fields.append(tags)
        dialog.set_extra_child(fields); dialog.add_response('cancel','Cancel'); dialog.add_response('save','Save')
        dialog.connect('response',lambda _d,r: (self.app_ref.store.update(self.note_id,category=category.get_text().strip(),tags=tags.get_text().strip()),self.app_ref.refresh()) if r=='save' else None)
        dialog.present(self)

    def export_note(self,*_):
        note=self.app_ref.store.get(self.note_id)
        tasks=self.app_ref.store.tasks(self.note_id)
        dialog=Gtk.FileDialog(title='Export note',initial_name=(note['title'] or 'note')+'.md')
        def finished(d,result):
            try:
                path=Path(d.save_finish(result).get_path())
                suffix=path.suffix.lower()
                if suffix=='.pdf': export_pdf(note,path,tasks)
                elif suffix=='.txt': export_text(note,path)
                elif suffix=='.md': export_markdown(note,path,tasks)
                else: raise ValueError('Use .txt, .md, or .pdf')
                self.meta.set_label('Note exported')
            except GLib.Error: pass
            except Exception as e: self.app_ref.toast(str(e))
        dialog.save(self,None,finished)

    def remind(self,*_):
        dialog=Adw.AlertDialog(heading='Reminder',body='Enter a local date and time in YYYY-MM-DD HH:MM format.')
        entry=Gtk.Entry(text=datetime.now().astimezone().strftime('%Y-%m-%d %H:%M'))
        repeat=Gtk.DropDown.new_from_strings(['Once','Daily','Weekly'])
        fields=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8); fields.append(entry); fields.append(repeat)
        dialog.set_extra_child(fields); dialog.add_response('cancel','Cancel'); dialog.add_response('save','Set reminder')
        dialog.connect('response',lambda _d,r: self._set_reminder(entry.get_text(),['none','daily','weekly'][repeat.get_selected()]) if r=='save' else None)
        dialog.present(self)
    def _set_reminder(self,value,rule='none'):
        try: stamp=parse_local(value)
        except ValueError: self.meta.set_label('Use YYYY-MM-DD HH:MM'); return
        self.app_ref.store.update(self.note_id,reminder_at=stamp,repeat_rule=rule); self.meta.set_label('Reminder set'); self.app_ref.refresh()
    def on_close(self,*_):
        if self._save_id: GLib.source_remove(self._save_id); self.save()
        self.app_ref.store.update(self.note_id,opened=1 if self.app_ref.quitting else 0,width=self.get_width(),height=self.get_height())
        self.app_ref.note_windows.pop(self.note_id,None)
        return False

class Dashboard(Adw.ApplicationWindow):
    SECTIONS = [('All Notes','all','view-grid-symbolic'),('Pinned','pinned','view-pin-symbolic'),('Recent','recent','document-open-recent-symbolic'),('To-Do Lists','todo','checkbox-checked-symbolic'),('Reminders','reminders','alarm-symbolic'),('Favorites','favorites','starred-symbolic'),('Archived','archive','document-save-symbolic'),('Trash','trash','user-trash-symbolic')]
    def __init__(self,app):
        super().__init__(application=app,title='StickyFlow',default_width=1120,default_height=740)
        self.app_ref=app; self.section='all'; self.category=''; self.color=''
        self.nav_buttons={}
        outer=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_content(outer)
        header=Adw.HeaderBar(); header.add_css_class('dashboard-header'); outer.append(header)
        self.sidebar_toggle=Gtk.ToggleButton(icon_name='sidebar-show-symbolic',tooltip_text='Show or hide sidebar',active=True)
        self.sidebar_toggle.connect('toggled',lambda b:self.sidebar.set_visible(b.get_active()))
        header.pack_start(self.sidebar_toggle)
        header.set_title_widget(Adw.WindowTitle(title='StickyFlow',subtitle='Capture Ideas. Stay Organised.'))
        self.search=Gtk.SearchEntry(placeholder_text='Search all notes',width_request=260)
        self.search.connect('search-changed',lambda *_:self.refresh())
        header.pack_start(self.search)
        menu=Gio.Menu()
        for label,action in [('Preferences','app.preferences'),('Import notes','app.import'),('Export all notes','app.export'),('Create backup','app.backup'),('Restore backup','app.restore'),('About StickyFlow','app.about')]: menu.append(label,action)
        header.pack_end(Gtk.MenuButton(icon_name='open-menu-symbolic',menu_model=menu,tooltip_text='Application menu'))
        add=Gtk.Button(label='＋  New note',tooltip_text='New note (Ctrl+N)')
        add.add_css_class('suggested-action'); add.connect('clicked',lambda *_:app.create_note())
        header.pack_end(add)
        new_task=Gtk.Button(icon_name='checkbox-checked-symbolic',tooltip_text='New checklist')
        new_task.connect('clicked',lambda *_:app.create_note('todo')); header.pack_end(new_task)
        self.view_btn=Gtk.ToggleButton(icon_name='view-list-symbolic',tooltip_text='Toggle list view',active=bool(app.store.setting('list_view',False)))
        self.view_btn.connect('toggled',lambda b:(app.store.set_setting('list_view',b.get_active()),self.refresh()))
        header.pack_end(self.view_btn)
        self.pane=Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,hexpand=True,vexpand=True)
        outer.append(self.pane)
        self.sidebar=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4,width_request=228,margin_top=18,margin_start=10,margin_end=10)
        self.sidebar.add_css_class('sidebar'); self.pane.append(self.sidebar)
        nav_label=Gtk.Label(label='LIBRARY',xalign=0,margin_start=14,margin_bottom=6)
        nav_label.add_css_class('sidebar-caption'); self.sidebar.append(nav_label)
        for label,section,icon in self.SECTIONS:
            b=self._sidebar_button(label,icon)
            b.connect('clicked',lambda _b,s=section:self.set_section(s))
            self.sidebar.append(b); self.nav_buttons[section]=b
        self.sidebar.append(Gtk.Separator(margin_top=14,margin_bottom=12))
        cat_label=Gtk.Label(label='CATEGORIES',xalign=0,margin_start=14,margin_bottom=6)
        cat_label.add_css_class('sidebar-caption'); self.sidebar.append(cat_label)
        self.categories_box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3)
        self.sidebar.append(self.categories_box)
        self.sidebar.append(Gtk.Box(vexpand=True))
        self.sidebar.append(Gtk.Label(label='Made by Rashidul',xalign=0,margin_start=14,margin_bottom=16,css_classes=['dim-label']))
        work=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=18,hexpand=True,margin_top=22,margin_start=24,margin_end=26,margin_bottom=16)
        self.pane.append(work)
        filters=Gtk.Box(spacing=10); work.append(filters)
        title_group=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2,hexpand=True)
        filters.append(title_group)
        self.heading=Gtk.Label(label='All Notes',xalign=0,css_classes=['title-1']); title_group.append(self.heading)
        self.count=Gtk.Label(label='',xalign=0,css_classes=['dim-label']); title_group.append(self.count)
        self.color_filter=Gtk.DropDown.new_from_strings(['All colours']+[c.title() for c in COLORS]); self.color_filter.connect('notify::selected',lambda *_:self._change_color()); filters.append(self.color_filter)
        self.sort=Gtk.DropDown.new_from_strings(['Recently edited','Title','Newest','Custom order']); self.sort.connect('notify::selected',lambda *_:self.refresh()); filters.append(self.sort)
        scroll=Gtk.ScrolledWindow(vexpand=True); work.append(scroll)
        self.flow=Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE,row_spacing=16,column_spacing=16,max_children_per_line=4,homogeneous=False)
        self.flow.set_valign(Gtk.Align.START); self.flow.set_halign(Gtk.Align.FILL)
        scroll.set_child(self.flow)
        self.refresh()

    def _sidebar_button(self,label,icon):
        button=Gtk.Button(halign=Gtk.Align.FILL)
        button.add_css_class('nav-button')
        content=Gtk.Box(spacing=12,margin_start=12,margin_end=10)
        image=Gtk.Image.new_from_icon_name(icon); image.set_pixel_size(18); content.append(image)
        text=Gtk.Label(label=label,xalign=0,hexpand=True); content.append(text)
        button.set_child(content)
        return button

    def _change_color(self):
        idx=self.color_filter.get_selected(); self.color='' if idx==0 else COLORS[idx-1]; self.refresh()
    def set_section(self,section,category=''):
        self.section=section; self.category=category; self.refresh()
    def refresh(self):
        names={section:label for label,section,_ in self.SECTIONS}
        self.heading.set_label(self.category or names.get(self.section,'Notes'))
        for key,button in self.nav_buttons.items():
            if key==self.section and not self.category: button.add_css_class('selected')
            else: button.remove_css_class('selected')
        while child:=self.flow.get_first_child():
            widget=child.get_child()
            pop=getattr(widget,'_context_popover',None)
            if pop: pop.unparent()
            self.flow.remove(child)
        while child:=self.categories_box.get_first_child(): self.categories_box.remove(child)
        for category in self.app_ref.store.categories():
            b=self._sidebar_button(category,'folder-symbolic')
            if self.category==category: b.add_css_class('selected')
            b.connect('clicked',lambda _b,c=category:self.set_section('all',c)); self.categories_box.append(b)
        sort=['updated','title','created','custom'][self.sort.get_selected()]
        notes=self.app_ref.store.list(self.section,self.search.get_text(),self.category,self.color,sort)
        self.count.set_label(f'{len(notes)} note'+('' if len(notes)==1 else 's'))
        self.flow.set_max_children_per_line(1 if self.view_btn.get_active() else 4)
        if not notes:
            empty=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,margin_top=88,margin_bottom=60)
            image=Gtk.Image.new_from_icon_name('document-new-symbolic'); image.set_pixel_size(52)
            image.add_css_class('dim-label'); empty.append(image)
            title=Gtk.Label(label='A clear space for your ideas',css_classes=['title-2']); empty.append(title)
            empty.append(Gtk.Label(label='Create a note to capture what matters.'))
            b=Gtk.Button(label='Create a note',halign=Gtk.Align.CENTER,margin_top=6)
            b.add_css_class('suggested-action'); b.connect('clicked',lambda *_:self.app_ref.create_note()); empty.append(b)
            self.flow.insert(empty,-1)
        for note in notes: self.flow.insert(self.card(note),-1)

    def card(self,note):
        list_mode=self.view_btn.get_active()
        content=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=9,margin_top=18,margin_bottom=17,margin_start=18,margin_end=18)
        button=Gtk.Button()
        button.add_css_class('note-card'); button.add_css_class('note-'+note['color'])
        button.set_size_request(260,102 if list_mode else 180)
        button.set_child(content)
        button.connect('clicked',lambda *_:self.app_ref.open_note(note['id']))
        top=Gtk.Box(spacing=5)
        title=Gtk.Label(label=note['title'] or 'Untitled note',xalign=0,ellipsize=3,hexpand=True,css_classes=['title-4'])
        top.append(title)
        if note['pinned']: top.append(Gtk.Image.new_from_icon_name('view-pin-symbolic'))
        if note['favorite']: top.append(Gtk.Image.new_from_icon_name('starred-symbolic'))
        content.append(top)
        preview=(note['body'] or ('Checklist' if note['kind']=='todo' else 'Empty note')).replace('\n',' ')
        body=Gtk.Label(label=preview[:180],xalign=0,wrap=True,lines=1 if list_mode else 3,ellipsize=3)
        body.add_css_class('card-preview'); content.append(body)
        if note['kind']=='todo':
            tasks=self.app_ref.store.tasks(note['id'])
            content.append(Gtk.Label(label=f"{sum(t['done'] for t in tasks)} of {len(tasks)} tasks done",xalign=0,css_classes=['card-meta']))
        label=('◷  ' if note['reminder_at'] else '')+(note['category']+'  ·  ' if note['category'] else '')+note['updated_at'][:10]
        content.append(Gtk.Label(label=label,xalign=0,css_classes=['card-meta']))
        menu=Gio.Menu()
        if note['status']=='trash':
            menu.append('Restore',f'app.restore-note({note["id"]})'); menu.append('Delete permanently',f'app.delete-note({note["id"]})')
        elif note['status']=='archive': menu.append('Restore',f'app.restore-note({note["id"]})')
        else:
            menu.append('Open',f'app.open-note({note["id"]})')
            menu.append('Duplicate',f'app.duplicate-note({note["id"]})')
            menu.append('Move earlier',f'app.move-note-up({note["id"]})')
            menu.append('Move later',f'app.move-note-down({note["id"]})')
            menu.append('Archive',f'app.archive-note({note["id"]})')
            menu.append('Move to Trash',f'app.trash-note({note["id"]})')
        pop=Gtk.PopoverMenu.new_from_model(menu); pop.set_parent(button); button._context_popover=pop
        right=Gtk.GestureClick(button=3); right.connect('pressed',lambda *_:pop.popup()); button.add_controller(right)
        return button

class StickyFlow(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.store=Store(); self.dashboard=None; self.note_windows={}; self.quitting=False
        for name,callback in [('new',lambda *_:self.create_note()),('new-task',lambda *_:self.create_note('todo')),('preferences',self.preferences),('import',self.import_file),('export',self.export_file),('backup',self.backup_file),('restore',self.restore_backup),('about',self.about)]:
            a=Gio.SimpleAction.new(name,None); a.connect('activate',callback); self.add_action(a)
        for name,callback in [('open-note',self.open_action),('duplicate-note',self.duplicate_action),('archive-note',self.archive_action),('trash-note',self.trash_action),('restore-note',self.restore_action),('delete-note',self.delete_action),('move-note-up',self.move_up_action),('move-note-down',self.move_down_action)]:
            a=Gio.SimpleAction.new(name,GLib.VariantType.new('i')); a.connect('activate',callback); self.add_action(a)
        for name,keys in [('new',['<Primary>n']),('new-task',['<Primary><Shift>n']),('preferences',['<Primary>comma'])]: self.set_accels_for_action('app.'+name,keys)
        self.set_accels_for_action('app.quit',['<Primary>q'])
        quit_action=Gio.SimpleAction.new('quit',None); quit_action.connect('activate',lambda *_:self.request_quit()); self.add_action(quit_action)
        self._notified=set()

    def request_quit(self):
        self.quitting=True
        self.quit()

    def do_startup(self):
        Adw.Application.do_startup(self)
        css=Gtk.CssProvider()
        css.load_from_path(str(Path(__file__).with_name('style.css')))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(),css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        GLib.timeout_add_seconds(30,self.check_reminders)
        GLib.timeout_add_seconds(3600,self.housekeeping)

    def do_activate(self):
        self.set_theme(self.store.setting('theme','system'))
        self.housekeeping()
        self.check_reminders()
        if self.dashboard is None: self.dashboard=Dashboard(self)
        self.dashboard.present()
        if self.store.setting('restore_session',True) and not getattr(self,'_session_restored',False):
            self._session_restored=True
            for row in self.store.db.execute("SELECT id FROM notes WHERE opened=1 AND status='active'").fetchall(): self.open_note(row['id'])

    def create_note(self,kind='note'):
        nid=self.store.create(color=self.store.setting('default_color','yellow'),kind=kind)
        self.refresh(); self.open_note(nid)
    def open_note(self,nid):
        if nid in self.note_windows: self.note_windows[nid].present(); return
        if not self.store.get(nid): return
        win=NoteWindow(self,nid); self.note_windows[nid]=win; win.present()
    def refresh(self):
        if self.dashboard: self.dashboard.refresh()
    def open_action(self,_a,p): self.open_note(p.get_int32())
    def duplicate_action(self,_a,p): self.open_note(self.store.duplicate(p.get_int32())); self.refresh()
    def archive_action(self,_a,p): self.store.update(p.get_int32(),status='archive'); self.refresh()
    def trash_action(self,_a,p): self.store.update(p.get_int32(),status='trash'); self.refresh()
    def restore_action(self,_a,p): self.store.update(p.get_int32(),status='active'); self.refresh()
    def move_up_action(self,_a,p): self.store.reorder_note(p.get_int32(),-1); self.refresh()
    def move_down_action(self,_a,p): self.store.reorder_note(p.get_int32(),1); self.refresh()
    def delete_action(self,_a,p):
        nid=p.get_int32()
        if self.store.setting('confirm_delete',True):
            d=Adw.AlertDialog(heading='Delete permanently?',body='This note cannot be recovered.')
            d.add_response('cancel','Cancel'); d.add_response('delete','Delete'); d.set_response_appearance('delete',Adw.ResponseAppearance.DESTRUCTIVE)
            d.connect('response',lambda _d,r:self._delete(nid) if r=='delete' else None); d.present(self.dashboard)
        else: self._delete(nid)
    def _delete(self,nid): self.store.delete_permanently(nid); self.refresh()

    def preferences(self,*_):
        win=Adw.PreferencesWindow(transient_for=self.dashboard,title='Preferences',default_width=540,default_height=650)
        appearance=Adw.PreferencesPage(title='Appearance',icon_name='applications-graphics-symbolic'); win.add(appearance)
        group=Adw.PreferencesGroup(title='Notes'); appearance.add(group)
        row=Adw.ComboRow(title='Default colour',model=Gtk.StringList.new([c.title() for c in COLORS]))
        row.set_selected(COLORS.index(self.store.setting('default_color','yellow')))
        row.connect('notify::selected',lambda r,*_:self.store.set_setting('default_color',COLORS[r.get_selected()])); group.add(row)
        theme=Adw.ComboRow(title='Theme',model=Gtk.StringList.new(['Follow system','Light','Dark']))
        theme.set_selected(['system','light','dark'].index(self.store.setting('theme','system')))
        theme.connect('notify::selected',lambda r,*_:self.set_theme(['system','light','dark'][r.get_selected()]))
        group.add(theme)
        fonts=Adw.ComboRow(title='Note font size',model=Gtk.StringList.new(['Small','Medium','Large']))
        fonts.set_selected([13,15,18].index(self.store.setting('font_size',15)) if self.store.setting('font_size',15) in (13,15,18) else 1)
        fonts.connect('notify::selected',lambda r,*_:self.store.set_setting('font_size',[13,15,18][r.get_selected()]))
        group.add(fonts)
        general=Adw.PreferencesPage(title='General',icon_name='emblem-system-symbolic'); win.add(general)
        gg=Adw.PreferencesGroup(title='Behaviour'); general.add(gg)
        for title,key,default in [('Restore open notes on launch','restore_session',True),('Confirm permanent deletion','confirm_delete',True),('Enable notifications','notifications',True)]:
            r=Adw.SwitchRow(title=title); r.set_active(self.store.setting(key,default))
            r.connect('notify::active',lambda r,_p,k=key:self.store.set_setting(k,r.get_active())); gg.add(r)
        data=Adw.PreferencesPage(title='Data',icon_name='drive-harddisk-symbolic'); win.add(data)
        dg=Adw.PreferencesGroup(title='Retention'); data.add(dg)
        for title,key,values,labels in [('Automatic backup','backup_days',[0,1,7,30],['Off','Daily','Weekly','Monthly']),('Empty Trash after','trash_cleanup_days',[0,7,30,90],['Never','7 days','30 days','90 days'])]:
            r=Adw.ComboRow(title=title,model=Gtk.StringList.new(labels))
            current=self.store.setting(key,values[2]); r.set_selected(values.index(current) if current in values else 2)
            r.connect('notify::selected',lambda row,_p,k=key,v=values:self.store.set_setting(k,v[row.get_selected()]))
            dg.add(r)
        win.present()

    def set_theme(self,choice):
        self.store.set_setting('theme',choice)
        Adw.StyleManager.get_default().set_color_scheme({'system':Adw.ColorScheme.DEFAULT,'light':Adw.ColorScheme.FORCE_LIGHT,'dark':Adw.ColorScheme.FORCE_DARK}[choice])

    def _file_dialog(self,title,save,callback,initial='stickyflow.json'):
        dialog=Gtk.FileDialog(title=title,initial_name=initial)
        method=dialog.save if save else dialog.open
        method(self.dashboard,None,lambda d,r:self._file_done(d,r,save,callback))
    def _file_done(self,dialog,result,save,callback):
        try:
            file=(dialog.save_finish(result) if save else dialog.open_finish(result))
            callback(Path(file.get_path()))
        except GLib.Error as e:
            if not e.matches(Gtk.DialogError, Gtk.DialogError.DISMISSED): self.toast(str(e))
        except Exception as e: self.toast(str(e))
    def toast(self,message):
        d=Adw.AlertDialog(heading='StickyFlow',body=message); d.add_response('ok','OK'); d.present(self.dashboard)
    def export_file(self,*_): self._file_dialog('Export notes',True,lambda p:(self.store.export_json(p),self.toast('Export complete')), 'stickyflow.json')
    def import_file(self,*_): self._file_dialog('Import notes',False,self._import_path)
    def _import_path(self,path):
        if path.suffix.lower()=='.json': count=self.store.import_json(path)
        elif path.suffix.lower() in ('.txt','.md'):
            title,body=import_text(path); self.store.create(title,body); count=1
        else: raise ValueError('Choose a .json, .txt, or .md file')
        self.refresh(); self.toast(f'Imported {count} note'+('' if count==1 else 's'))
    def backup_file(self,*_): self._file_dialog('Create backup',True,lambda p:(self.store.backup(p),self.toast('Backup created')), 'stickyflow-backup.db')
    def restore_backup(self,*_): self._file_dialog('Restore backup',False,lambda p:(self.store.restore(p),self.refresh(),self.toast('Backup restored')))
    def about(self,*_):
        Adw.AboutDialog(application_name='StickyFlow',application_icon=APP_ID,version=__version__,developer_name='Rashidul',developers=['Rashidul']).present(self.dashboard)

    def housekeeping(self):
        days=int(self.store.setting('trash_cleanup_days',30))
        if days > 0: self.store.cleanup_trash(days)
        interval=int(self.store.setting('backup_days',7))
        if interval > 0:
            backup_dir=Path(self.store.setting('backup_dir',str(self.store.path.parent/'backups')))
            backup_dir.mkdir(parents=True,exist_ok=True,mode=0o700)
            backups=sorted(backup_dir.glob('stickyflow-*.db'))
            latest=max((p.stat().st_mtime for p in backups),default=0)
            if datetime.now().timestamp()-latest >= interval*86400:
                self.store.backup(backup_dir/('stickyflow-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.db'))
                for old in backups[:-9]: old.unlink(missing_ok=True)
        return GLib.SOURCE_CONTINUE

    def check_reminders(self):
        if not self.store.setting('notifications',True): return GLib.SOURCE_CONTINUE
        current=datetime.now(timezone.utc)
        for note in self.store.list(section='reminders'):
            try: due=datetime.fromisoformat(note['reminder_at']).astimezone(timezone.utc)
            except (TypeError,ValueError): continue
            if due > current or note['id'] in self._notified: continue
            notification=Gio.Notification.new(note['title'] or 'StickyFlow reminder')
            notification.set_body(note['body'][:120] or 'Your note is due')
            notification.set_default_action_and_target_value('app.open-note',GLib.Variant('i',note['id']))
            self.send_notification(f'note-{note["id"]}',notification)
            self._notified.add(note['id'])
            upcoming=next_due(note['reminder_at'],note['repeat_rule'],current)
            if upcoming:
                self.store.update(note['id'],reminder_at=upcoming); self._notified.discard(note['id'])
        return GLib.SOURCE_CONTINUE

def main():
    import sys
    return StickyFlow().run(sys.argv)
